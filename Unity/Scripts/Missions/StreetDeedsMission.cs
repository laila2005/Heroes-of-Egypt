using System;
using System.Collections.Generic;
using HeroesOfEgypt.Gameplay;
using HeroesOfEgypt.Players;
using HeroesOfEgypt.Story;
using HeroesOfEgypt.UI;
using HeroesOfEgypt.World;
using UnityEngine;
using UnityEngine.AI;
using Random = UnityEngine.Random;

namespace HeroesOfEgypt.Missions
{
    /// <summary>
    /// Little good deeds that pop up around the heroes wherever they walk (alongside the story): someone nearby needs a
    /// hand and a gold marker floats over them. Walk up and press Interact to help:
    ///  - Teta's shopping: carry her heavy bags to her building's doorman (quick = bonus).
    ///  - A lost child: they hold on to you; find their mother (waypoint). Don't leave them behind.
    ///  - A visitor or a new student looking for a landmark: walk them there and hear a real fact about the place.
    ///  - A fruit seller's cart tipped over: grab the rolling oranges before they are gone (timed).
    ///  - Ramadan, the last 90 minutes before Maghrib: hand out dates and water to passers-by (timed).
    /// Every deed pays through Kindness (streak multiplier, today's goals). Nothing fails harshly: ignore an offer and it
    /// simply goes away; the timed ones pay for what you managed.
    /// </summary>
    public class StreetDeedsMission : Mission
    {
        [Serializable] public class Landmark
        {
            public string name;
            public Vector3 position;
            [TextArea] public string fact;
            public bool campus;
        }

        [Header("Street good deeds")]
        public GameObject[] peoplePrefabs;
        public Landmark[] landmarks;
        public Material markerMaterial, fruitMaterial, bagMaterial;
        public GameObject bagModel, crateModel, fruitModel;      // a paper shopping bag, the dates crate, an orange
        public Vector2 secondsBetweenOffers = new Vector2(18f, 35f);
        public float offerMinDistance = 16f, offerMaxDistance = 40f, offerLifetime = 150f;
        public Vector3 downtown, islamicCairo, campus;

        enum Kind { Groceries, LostChild, Directions, Fruit, Dates }
        enum Phase { Idle, Offered, Active }

        Phase _phase = Phase.Idle;
        Kind _kind;
        GameObject _giver, _other, _bags, _ownTarget;
        QuestMarker _marker;
        Transform _target;
        DeedFollower _follower;
        HeroController _helper;
        Landmark _landmark;
        readonly List<GameObject> _fruit = new List<GameObject>();
        readonly HashSet<AI.Pedestrian> _served = new HashSet<AI.Pedestrian>();
        AI.Pedestrian[] _passers = Array.Empty<AI.Pedestrian>();
        float _cooldown = 12f, _offeredAt, _startedAt, _limit, _passerScan;
        int _count, _need;
        bool _greeted;
        string _giverName, _otherName;

        const int WalkMask = NavMesh.AllAreas & ~(1 << AI.Pedestrian.RoadArea);
        public override int HudPriority => 5;
        public override Transform ObjectiveTarget => _phase != Phase.Active ? null : FollowerLost() ? _follower.transform : _target;

        protected override void Start()
        {
            reputationReward = 0;                          // deeds pay through Kindness (streaks, today's goals)
            base.Start();
        }

        // ---------- HUD ----------

        public override string Objective
        {
            get
            {
                if (_phase != Phase.Active) return title;
                string left = TimeLeftText();
                switch (_kind)
                {
                    case Kind.Groceries: return $"Carry {_giverName}'s shopping to {_otherName}{left}";
                    case Kind.LostChild:
                        return FollowerLost()
                            ? $"{_giverName} can't keep up - go back for them"
                            : $"Take {_giverName} to {_otherName}";
                    case Kind.Directions:
                        return FollowerLost()
                            ? $"{_giverName} lost sight of you - go back"
                            : $"Walk {_giverName} to {_landmark?.name}";
                    case Kind.Fruit: return $"Grab the rolling oranges: {_count}/{_need}{left}";
                    case Kind.Dates: return $"Hand dates and water to passers-by: {_count}/{_need}{left}";
                }
                return title;
            }
        }

        string TimeLeftText()
        {
            if (_limit <= 0f) return "";
            float t = Mathf.Max(0f, _limit - (Time.time - _startedAt));
            return $"  -  {(int)t / 60}:{(int)t % 60:00}";
        }

        bool FollowerLost()
        {
            if (!_follower || !_follower.leader) return false;
            return Flat(_follower.transform.position, _follower.leader.position) > 22f;
        }

        // ---------- the loop ----------

        void Update()
        {
            switch (_phase)
            {
                case Phase.Idle: TickIdle(); break;
                case Phase.Offered: TickOffer(); break;
                case Phase.Active: TickActive(); break;
            }
        }

        HeroController Leader()
        {
            var zain = StoryHeroes.Zain;
            if (zain && !zain.CurrentVehicle && !zain.InputLocked) return zain;
            foreach (var h in StoryHeroes.All()) if (h && !h.CurrentVehicle && !h.InputLocked) return h;
            return null;
        }

        void TickIdle()
        {
            _cooldown -= Time.deltaTime;
            if (_cooldown > 0f || peoplePrefabs == null || peoplePrefabs.Length == 0) return;
            _cooldown = 4f;                                                   // retry soon if nothing fits right now
            if (StoryMission.UrgentLevelActive) return;                      // not while a level runs against the clock
            var hero = Leader();
            if (!hero || DialogueOpen()) return;                              // not during cut-scenes and conversations
            if (!NavMesh.SamplePosition(hero.transform.position, out var hh, 3f, NavMesh.AllAreas)) return;   // off the walkable city
            TryOffer(hero, hh.position);
        }

        void TryOffer(HeroController hero, Vector3 heroPos)
        {
            bool campusNear = Flat(heroPos, campus) < 500f;
            var kinds = new List<Kind> { Kind.Fruit, Kind.Directions };
            if (!campusNear) { kinds.Add(Kind.Groceries); kinds.Add(Kind.LostChild); kinds.Add(Kind.LostChild); kinds.Add(Kind.Groceries); }
            var clock = Core.GameClock.Instance;
            bool ramadan = Seasons.SeasonManager.Instance && Seasons.SeasonManager.Instance.IsRamadan;
            if (ramadan && clock && clock.HoursUntilMaghrib > 0f && clock.HoursUntilMaghrib < 1.5f && !campusNear) { kinds.Add(Kind.Dates); kinds.Add(Kind.Dates); }
            var kind = kinds[Random.Range(0, kinds.Count)];

            if (!FindSpot(heroPos, offerMinDistance, offerMaxDistance, heroPos, out var spot)) return;
            Landmark lm = null;
            if (kind == Kind.Directions)
            {
                lm = PickLandmark(spot, campusNear);
                if (lm == null) kind = campusNear ? Kind.Fruit : Kind.Groceries;
            }
            Offer(kind, spot, lm, campusNear);
        }

        void Offer(Kind kind, Vector3 spot, Landmark lm, bool campusNear)
        {
            _kind = kind; _landmark = lm; _greeted = false;
            string line;
            switch (kind)
            {
                case Kind.Groceries:
                    _giverName = Pick("Teta Samira", "Teta Fawzeya", "Hagga Nabila", "Teta Aziza");
                    title = $"{_giverName}'s shopping";
                    line = "Ya ibni... these bags are so heavy, and my building is just down the street. Could you help me?";
                    break;
                case Kind.LostChild:
                    _giverName = Pick("little Youssef", "little Malak", "little Omar", "little Farida");
                    title = "A lost child";
                    line = "*sniff* ...Mama? I can't find my mama...";
                    break;
                case Kind.Directions:
                    _giverName = campusNear ? Pick("Malak, a first-year student", "Kareem, a first-year student")
                                            : Pick("Emma, a visitor from Germany", "Kenji, a visitor from Japan", "Lucia, a visitor from Spain", "Amara, a visitor from Nigeria");
                    title = "Show the way";
                    line = campusNear ? $"Excuse me! It's my first week... where is the {lm.name}?"
                                      : $"Excuse me, sorry! Do you know the way to the {lm.name}? My map app gave up on me.";
                    break;
                case Kind.Fruit:
                    _giverName = Pick("Amm Hassan the fruit seller", "Amm Sayed the fruit seller", "Hagg Mabrouk the fruit seller");
                    title = "Spilled oranges";
                    line = "Ya nahar abyad! My cart tipped over - my oranges are rolling everywhere!";
                    break;
                default:
                    _giverName = Pick("Ahmed from the Ramadan volunteers", "Salma from the Ramadan volunteers");
                    title = "Dates before Maghrib";
                    line = "Maghrib is close! Help us hand out dates and water to people on their way home?";
                    break;
            }
            _giver = SpawnPerson(spot, kind == Kind.LostChild ? 0.62f : 1f, false);
            if (!_giver) { _cooldown = 6f; return; }
            _giver.name = "Deed giver (" + _giverName + ")";
            var g = _giver.AddComponent<DeedGiver>();
            g.mission = this;
            var trigger = _giver.AddComponent<SphereCollider>();
            trigger.isTrigger = true; trigger.radius = 1.5f / _giver.transform.localScale.x; trigger.center = Vector3.up * 0.8f;
            _marker = QuestMarker.Attach(_giver.transform, kind == Kind.LostChild ? 1.75f : 2.55f, markerMaterial);
            _giverLine = line;
            _phase = Phase.Offered;
            _offeredAt = Time.time;
            UiAudio.Play(UiAudio.Offer, 0.8f);
            StoryEvents.Toast("Someone nearby needs a hand  (follow the gold marker)");
        }

        string _giverLine;

        public string OfferPrompt => _phase switch
        {
            Phase.Offered => _kind switch
            {
                Kind.Groceries => $"Help {_giverName} with her shopping",
                Kind.LostChild => $"Help {_giverName} find their mother",
                Kind.Directions => $"Show {FirstName(_giverName)} the way to the {_landmark?.name}",
                Kind.Fruit => $"Help {FirstName(_giverName)} save his oranges",
                _ => "Help hand out dates and water",
            },
            _ => null,
        };

        void TickOffer()
        {
            if (!_giver) { EndOffer(10f); return; }
            HeroController near = StoryHeroes.Nearest(_giver.transform.position, out float d);
            if (near && d < 9f)
            {
                FaceTowards(_giver.transform, near.transform.position);
                if (!_greeted) { _greeted = true; StoryEvents.Subtitle(_giverName, _giverLine, 5f); }
            }
            // ignored for long, or everybody walked away: the moment passes
            if (Time.time - _offeredAt > offerLifetime || (near && d > 130f)) EndOffer(Random.Range(secondsBetweenOffers.x, secondsBetweenOffers.y));
        }

        void EndOffer(float cooldown)
        {
            Cleanup();
            _phase = Phase.Idle;
            _cooldown = cooldown;
        }

        /// <summary>Interact on the person who asked for help.</summary>
        public bool Accept(HeroController hero)
        {
            if (_phase != Phase.Offered || !hero) return false;
            _helper = hero;
            if (_marker) { Destroy(_marker.gameObject); _marker = null; }
            if (State != MissionState.NotStarted) ResetMission();
            _phase = Phase.Active;
            _startedAt = Time.time;
            _limit = 0f; _count = 0;
            var spot = _giver.transform.position;
            switch (_kind)
            {
                case Kind.Groceries:
                {
                    _otherName = Pick("Amm Mahmoud the doorman", "Amm Ragab the doorman", "Amm Shaaban the doorman");
                    if (!FindSpot(spot, 30f, 65f, hero.transform.position, out var door)) door = spot + hero.transform.forward * 30f;
                    _other = SpawnPerson(door, 1f, false);
                    _target = MakeTarget(_other ? _other.transform : null, door);
                    if (_other) QuestMarker.Attach(_other.transform, 2.55f, markerMaterial);
                    _limit = 100f;
                    CarryBags(hero, true);
                    StoryEvents.Subtitle(_giverName, $"Allah ykhallik! Give them to {_otherName} at my building - I'll take the lift.", 5f);
                    break;
                }
                case Kind.LostChild:
                {
                    string first = FirstName(_giverName);
                    _otherName = $"{first}'s mother";
                    if (!FindSpot(spot, 45f, 90f, hero.transform.position, out var mom)) mom = spot + hero.transform.forward * 45f;
                    _other = SpawnPerson(mom, 1f, false);
                    _target = MakeTarget(_other ? _other.transform : null, mom);
                    if (_other) QuestMarker.Attach(_other.transform, 2.55f, markerMaterial);
                    _follower = MakeFollower(_giver, hero, 3.8f, 1.4f);
                    StoryEvents.Subtitle(_giverName, "...You know where Mama is? *holds your hand*", 4f);
                    break;
                }
                case Kind.Directions:
                {
                    _target = MakeTarget(null, _landmark.position);
                    _follower = MakeFollower(_giver, hero, 4.2f, 1.9f);
                    StoryEvents.Subtitle(_giverName, "Thank you so much! Lead the way.", 3.5f);
                    break;
                }
                case Kind.Fruit:
                {
                    _need = 10; _limit = 40f;
                    for (int i = 0; i < _need; i++)
                        if (FindSpot(spot, 2.5f, 10f, spot, out var p, false)) _fruit.Add(MakeFruit(p));
                    _need = _fruit.Count;
                    _target = MakeTarget(_giver.transform, spot);
                    StoryEvents.Subtitle(_giverName, "Quick, quick! Before the cars squash them!", 3f);
                    break;
                }
                case Kind.Dates:
                {
                    _need = 8; _limit = 75f;
                    _served.Clear();
                    _target = null;
                    CarryBags(hero, true);
                    StoryEvents.Subtitle(_giverName, "Walk up to people - a bag of dates and a bottle of water each. Ramadan Kareem!", 5f);
                    break;
                }
            }
            Begin();
            UiAudio.Play(UiAudio.Select);
            return true;
        }

        void TickActive()
        {
            if (_giver && _follower == null && (_kind == Kind.Groceries || _kind == Kind.Fruit || _kind == Kind.Dates))
            {
                var near = StoryHeroes.Nearest(_giver.transform.position, out float gd);
                if (near && gd < 10f) FaceTowards(_giver.transform, near.transform.position);
            }
            switch (_kind)
            {
                case Kind.Groceries:
                    if (_target && AnyHeroWithin(_target.position, 3f, true)) Done(Kind.Groceries, 30, Time.time - _startedAt < 45f ? 15 : 0,
                        $"{_giverName}'s shopping",
                        _otherName, $"Ah, {FirstName(_giverName)}'s bags! Shukran ya basha, she'll be so happy.");
                    break;
                case Kind.LostChild:
                    if (_target && _follower && AnyHeroWithin(_target.position, 5f, true) && Flat(_follower.transform.position, _target.position) < 7f)
                        Done(Kind.LostChild, 45, 0, $"Reunited {FirstName(_giverName)} with family", _otherName,
                             $"{FirstName(_giverName)}! Ya habibi, I was so scared! Thank you, thank you - may God reward you.");
                    break;
                case Kind.Directions:
                    if (_follower && AnyHeroWithin(_landmark.position, 16f, true) && Flat(_follower.transform.position, _landmark.position) < 16f)
                        Done(Kind.Directions, 40, 0, $"Showed {FirstName(_giverName)} the {_landmark.name}", _giverName,
                             string.IsNullOrEmpty(_landmark.fact) ? "We made it! Thank you, my friend!" : "We made it, thank you! " + _landmark.fact, 8f);
                    break;
                case Kind.Fruit:
                    for (int i = _fruit.Count - 1; i >= 0; i--)
                    {
                        var f = _fruit[i];
                        if (!f) { _fruit.RemoveAt(i); continue; }
                        f.transform.Rotate(0f, 0f, 220f * Time.deltaTime, Space.Self);
                        if (!AnyHeroWithin(f.transform.position, 1.3f, false)) continue;
                        Destroy(f); _fruit.RemoveAt(i); _count++;
                        UiAudio.Play(UiAudio.Pickup);
                    }
                    if (_count >= _need) Done(Kind.Fruit, 3 * _count, 20, "Saved the fruit seller's oranges", _giverName, "Every single one! Take one for yourself, ya batal!");
                    else if (TimeUp()) TimedOut("oranges", _giverName, "Ah, the rest rolled into the drain. Thank you anyway, ya ibni!", 3);
                    break;
                case Kind.Dates:
                    _passerScan -= Time.deltaTime;
                    if (_passerScan <= 0f) { _passerScan = 1f; _passers = FindObjectsByType<AI.Pedestrian>(FindObjectsSortMode.None); }
                    foreach (var p in _passers)
                    {
                        if (!p || _served.Contains(p) || !AnyHeroWithin(p.transform.position, 2.3f, false)) continue;
                        _served.Add(p); _count++;
                        UiAudio.Play(UiAudio.Pickup);
                        if (_count % 3 == 1) StoryEvents.Subtitle(PasserName(p), Pick("Ramadan Kareem! Allah ykremak!", "Shukran ya habibi, kol sana w enta tayeb!", "Dates? Just in time - God bless you!"), 2.5f);
                        if (_count >= _need) break;
                    }
                    if (_count >= _need) Done(Kind.Dates, 4 * _count, 25, "Handed out dates before Maghrib", _giverName, "All of them! You're a natural. Ramadan Kareem!");
                    else if (TimeUp()) TimedOut("bags", _giverName, "Maghrib is here! Thank you for helping - the rest go to the mosque.", 4);
                    break;
            }
        }

        bool TimeUp() => _limit > 0f && Time.time - _startedAt > _limit;

        void TimedOut(string what, string speaker, string line, int perItem)
        {
            StoryEvents.Subtitle(speaker, line, 4f);
            if (_count > 0) { Done(_kind, perItem * _count, 0, $"{_count} {what} handed out", null, null); return; }
            Cleanup();
            ResetMission();
            _phase = Phase.Idle;
            _cooldown = Random.Range(secondsBetweenOffers.x, secondsBetweenOffers.y);
        }

        void Done(Kind kind, int points, int bonus, string reason, string speaker, string line, float seconds = 4.5f)
        {
            if (!string.IsNullOrEmpty(line)) StoryEvents.Subtitle(speaker, line, seconds);
            string key = kind switch
            {
                Kind.Groceries => Kindness.Groceries, Kind.LostChild => Kindness.LostChild, Kind.Directions => Kindness.Directions,
                Kind.Fruit => Kindness.Fruit, _ => Kindness.Dates,
            };
            Kindness.RegisterDeed(key, points + bonus, reason, DistrictAt(_helper ? _helper.transform.position : transform.position));
            if (_helper) Kindness.Cheer(_helper.transform.position);
            Complete(0);
            UiAudio.Play(UiAudio.MissionComplete, 0.8f);
            if (_follower && _other) { _follower.leader = _other.transform; _follower.hero = null; _follower.gap = 1.1f; }   // the child runs to mum
            if (_other) foreach (var qm in _other.GetComponentsInChildren<QuestMarker>()) Destroy(qm.gameObject);
            // the finished deed's people stay a few seconds (the child running to mum, a wave goodbye), then go;
            // they are handed over, so this never touches the next deed
            foreach (var f in _fruit) if (f) Destroy(f);
            _fruit.Clear();
            var leftovers = new List<GameObject> { _giver, _other, _ownTarget };
            _giver = _other = _ownTarget = null; _marker = null; _follower = null;
            StartCoroutine(DestroyLater(leftovers, 6f));
            _phase = Phase.Idle;
            _cooldown = Random.Range(secondsBetweenOffers.x, secondsBetweenOffers.y) + 6f;
            CarryBags(_helper, false);
            _target = null;
        }

        static System.Collections.IEnumerator DestroyLater(List<GameObject> gos, float seconds)
        {
            yield return new WaitForSeconds(seconds);
            foreach (var g in gos) if (g) Destroy(g);
        }

        void Cleanup()
        {
            if (_giver) Destroy(_giver);
            if (_other) Destroy(_other);
            foreach (var f in _fruit) if (f) Destroy(f);
            _fruit.Clear();
            if (_ownTarget) Destroy(_ownTarget);
            CarryBags(_helper, false);
            _giver = _other = _ownTarget = null; _marker = null; _follower = null; _target = null;
        }

        protected override void OnEnd() { }

        // ---------- test aids (CaptureBridge) ----------

        /// <summary>Offer this kind of deed right now, a few metres from the leading hero.</summary>
        public bool DebugOffer(string kind)
        {
            if (!Enum.TryParse(kind, true, out Kind k) || _phase == Phase.Active) return false;
            if (_phase == Phase.Offered) EndOffer(0f);
            var hero = Leader();
            if (!hero || !NavMesh.SamplePosition(hero.transform.position, out var hh, 3f, NavMesh.AllAreas)) return false;
            bool campusNear = Flat(hh.position, campus) < 500f;
            if (!FindSpot(hh.position, 5f, 12f, hh.position, out var spot)) return false;
            Landmark lm = k == Kind.Directions ? PickLandmark(spot, campusNear) : null;
            if (k == Kind.Directions && lm == null) return false;
            Offer(k, spot, lm, campusNear);
            return _phase == Phase.Offered;
        }

        public Vector3? GiverPosition => _giver ? _giver.transform.position : (Vector3?)null;

        /// <summary>After a test teleport: the child / visitor holding on to the hero comes along.</summary>
        public void DebugBringFollower(Vector3 near)
        {
            if (!_follower) return;
            var agent = _follower.GetComponent<NavMeshAgent>();
            if (agent && NavMesh.SamplePosition(near - Vector3.forward * 1.5f, out var hit, 4f, NavMesh.AllAreas)) agent.Warp(hit.position);
        }
        public string DebugState => $"{_phase} {_kind} {_count}/{_need} giver={(_giver ? _giver.name : "-")} target={(_target ? _target.name : "-")}";

        // ---------- helpers ----------

        static float Flat(Vector3 a, Vector3 b) { a.y = b.y = 0f; return Vector3.Distance(a, b); }

        static bool DialogueOpen() => AI.DialogueUI.IsOpen || UI.PauseMenu.IsPaused;

        static bool AnyHeroWithin(Vector3 p, float r, bool onFootOnly)
        {
            foreach (var h in StoryHeroes.All())
                if (h && (!onFootOnly || !h.CurrentVehicle) && Flat(h.transform.position, p) < r && Mathf.Abs(h.transform.position.y - p.y) < 3f) return true;
            return false;
        }

        static void FaceTowards(Transform t, Vector3 p)
        {
            var d = p - t.position; d.y = 0f;
            if (d.sqrMagnitude < 0.04f) return;
            t.rotation = Quaternion.Slerp(t.rotation, Quaternion.LookRotation(d), Time.deltaTime * 4f);
        }

        static string Pick(params string[] s) => s[Random.Range(0, s.Length)];
        static string FirstName(string n)
        {
            n = n.Replace("little ", "");
            int c = n.IndexOf(',');
            if (c > 0) n = n.Substring(0, c);
            int the = n.IndexOf(" the ", StringComparison.Ordinal);
            return the > 0 ? n.Substring(0, the) : n;
        }

        static string PasserName(AI.Pedestrian p)
        {
            var talk = p.GetComponent<AI.NpcDialogueClient>();
            return talk && talk.persona != null && !string.IsNullOrEmpty(talk.persona.displayName) ? talk.persona.displayName : "Passer-by";
        }

        string DistrictAt(Vector3 p)
        {
            float a = Flat(p, downtown), b = Flat(p, islamicCairo), c = Flat(p, campus);
            return c < a && c < b ? "SUTech" : a < b ? "Downtown" : "Islamic Cairo";
        }

        /// <summary>A walkable pavement spot between min and max metres from a point, reachable on foot from 'from'.</summary>
        static bool FindSpot(Vector3 centre, float min, float max, Vector3 from, out Vector3 spot, bool needPath = true)
        {
            var path = new NavMeshPath();
            for (int i = 0; i < 24; i++)
            {
                float a = Random.value * Mathf.PI * 2f, r = Random.Range(min, max);
                var p = centre + new Vector3(Mathf.Cos(a) * r, 0f, Mathf.Sin(a) * r);
                if (!NavMesh.SamplePosition(p, out var hit, 3f, WalkMask)) continue;
                float d = Flat(hit.position, centre);
                if (d < min * 0.8f || d > max * 1.2f) continue;
                if (needPath && (!NavMesh.CalculatePath(from, hit.position, new NavMeshQueryFilter { agentTypeID = 0, areaMask = NavMesh.AllAreas }, path) || path.status != NavMeshPathStatus.PathComplete)) continue;
                spot = hit.position;
                return true;
            }
            spot = centre;
            return false;
        }

        Landmark PickLandmark(Vector3 from, bool campusNear)
        {
            if (landmarks == null) return null;
            var path = new NavMeshPath();
            var options = new List<Landmark>();
            foreach (var l in landmarks)
            {
                if (l == null || l.campus != campusNear) continue;
                float d = Flat(l.position, from);
                if (d < (campusNear ? 30f : 35f) || d > 320f) continue;
                if (!NavMesh.SamplePosition(l.position, out var hit, 12f, NavMesh.AllAreas)) continue;
                if (!NavMesh.CalculatePath(from, hit.position, new NavMeshQueryFilter { agentTypeID = 0, areaMask = NavMesh.AllAreas }, path) || path.status != NavMeshPathStatus.PathComplete) continue;
                options.Add(l);
            }
            return options.Count > 0 ? options[Random.Range(0, options.Count)] : null;
        }

        GameObject SpawnPerson(Vector3 at, float scale, bool walking)
        {
            var prefab = peoplePrefabs[Random.Range(0, peoplePrefabs.Length)];
            if (!prefab) return null;
            var go = Instantiate(prefab, at, Quaternion.Euler(0f, Random.Range(0f, 360f), 0f));
            go.transform.localScale = Vector3.one * scale;
            foreach (var p in go.GetComponentsInChildren<AI.Pedestrian>(true)) DestroyImmediate(p);
            foreach (var t in go.GetComponentsInChildren<AI.NpcDialogueClient>(true)) DestroyImmediate(t);
            foreach (var c in go.GetComponentsInChildren<Collider>(true)) c.enabled = false;
            var agent = go.GetComponent<NavMeshAgent>();
            if (agent) agent.enabled = walking;
            go.SetActive(true);
            var anim = go.GetComponentInChildren<Animator>();
            if (anim && anim.runtimeAnimatorController) anim.SetBool(Animator.StringToHash("Grounded"), true);
            return go;
        }

        static DeedFollower MakeFollower(GameObject who, HeroController leader, float run, float gap)
        {
            var agent = who.GetComponent<NavMeshAgent>();
            if (!agent) return null;
            agent.enabled = true;
            if (NavMesh.SamplePosition(who.transform.position, out var hit, 3f, NavMesh.AllAreas)) agent.Warp(hit.position);
            agent.SetAreaCost(AI.Pedestrian.RoadArea, 4f);
            var f = who.AddComponent<DeedFollower>();
            f.leader = leader.transform; f.hero = leader; f.runSpeed = run; f.gap = gap;
            f.animScale = who.transform.localScale.x;
            return f;
        }

        Transform MakeTarget(Transform follow, Vector3 at)
        {
            if (follow) return follow;
            if (_ownTarget) Destroy(_ownTarget);
            var t = new GameObject("DeedTarget").transform;
            t.position = at;
            _ownTarget = t.gameObject;
            return t;
        }

        GameObject MakeFruit(Vector3 p)
        {
            GameObject f;
            if (fruitModel) { f = Instantiate(fruitModel); FitSize(f, 0.22f); }    // a real orange, a bit big so it reads from afar
            else
            {
                f = GameObject.CreatePrimitive(PrimitiveType.Sphere);
                f.transform.localScale = Vector3.one * 0.2f;
                if (fruitMaterial) f.GetComponent<Renderer>().sharedMaterial = fruitMaterial;
            }
            f.name = "Orange";
            foreach (var c in f.GetComponentsInChildren<Collider>()) Destroy(c);
            f.transform.position = p + Vector3.up * 0.12f;
            foreach (var r in f.GetComponentsInChildren<Renderer>()) r.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            return f;
        }

        /// <summary>Scale a model so its largest side is this many metres.</summary>
        static void FitSize(GameObject g, float metres)
        {
            var rs = g.GetComponentsInChildren<Renderer>();
            if (rs.Length == 0) return;
            var b = rs[0].bounds; foreach (var r in rs) b.Encapsulate(r.bounds);
            float big = Mathf.Max(b.size.x, Mathf.Max(b.size.y, b.size.z));
            if (big > 1e-4f) g.transform.localScale *= metres / big;
        }

        /// <summary>Two paper shopping bags in the hero's hands (Teta's shopping), or the crate of dates and water
        /// held in front (the Ramadan volunteers).</summary>
        void CarryBags(HeroController hero, bool on)
        {
            if (!on) { if (_bags) Destroy(_bags); _bags = null; return; }
            if (!hero || _bags) return;
            _bags = new GameObject("CarriedBags");
            _bags.transform.SetParent(hero.transform, false);
            if (_kind == Kind.Dates && crateModel)
            {
                var c = Instantiate(crateModel, _bags.transform, false);
                FitSize(c, 0.5f);
                c.transform.localPosition = new Vector3(0f, 0.95f, 0.38f);
                foreach (var col in c.GetComponentsInChildren<Collider>()) Destroy(col);
                return;
            }
            foreach (float side in new[] { -0.36f, 0.36f })
            {
                GameObject b;
                if (bagModel) { b = Instantiate(bagModel, _bags.transform, false); FitSize(b, 0.4f); }
                else
                {
                    b = GameObject.CreatePrimitive(PrimitiveType.Cube);
                    b.transform.SetParent(_bags.transform, false);
                    b.transform.localScale = new Vector3(0.18f, 0.3f, 0.24f);
                    if (bagMaterial) b.GetComponent<Renderer>().sharedMaterial = bagMaterial;
                }
                foreach (var col in b.GetComponentsInChildren<Collider>()) Destroy(col);
                b.transform.localPosition = new Vector3(side, 0.5f, 0.06f);
                b.transform.localRotation = Quaternion.Euler(0f, side > 0f ? 10f : -10f, 0f);
            }
        }
    }

}
