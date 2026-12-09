using System.Collections;
using System.Collections.Generic;
using HeroesOfEgypt.Story;
using HeroesOfEgypt.World;
using UnityEngine;

namespace HeroesOfEgypt.Missions
{
    /// <summary>
    /// SUHOOR ON THE NILE (سحور على النيل) - 25 Ramadan, a little after three in the morning. Rayes Sayed's feluccas take
    /// families out on the river for suhoor every night of the last ten days, but tonight the kitchen boat's engine died at
    /// the dock with all the suhoor boxes aboard. Take the red jet car: two boxes at a time, drive alongside each felucca
    /// (slow down and match her speed until the handover is done), come back to the pontoon for more, and get every
    /// felucca fed before Fajr. Each felucca's lanterns light up when her suhoor arrives. A paper fanous a child drops in
    /// the river is a bonus to catch. Stars by time.
    /// </summary>
    public class NileSuhoorMission : StoryMission
    {
        [Header("The jet car and the dock")]
        public DrivableCar jetCar;
        [Tooltip("Where the boxes are loaded (the jet car's mooring at the pontoon).")]
        public Transform loadingSpot;
        public StoryNpc rayes;
        [Tooltip("The stack of suhoor boxes on the pontoon (shrinks as the trips go out).")]
        public GameObject[] boxStack;

        [Header("The feluccas waiting for suhoor")]
        public DrivableCar[] feluccas;
        public string[] felucaNames;
        [Tooltip("Each felucca's lantern light, dim until her suhoor arrives.")]
        public Light[] lanterns;
        [Tooltip("Each felucca's strings of coloured lights, switched on when her suhoor arrives.")]
        public GameObject[] fairyLights;
        [Tooltip("Where each felucca drops anchor for the closing scene, lit up by the dock.")]
        public Transform[] outroSpots;

        [Header("The fanous in the river (bonus)")]
        public Transform floatingFanous;
        public int fanousBonus = 40;

        [Header("Rules")]
        public float minutes = 9f;
        public int boxesPerTrip = 2;
        [Tooltip("Close enough to pass a box across (metres from the felucca's hull line, bow to stern).")]
        public float handoverDistance = 6.5f;
        [Tooltip("Speed difference allowed while passing the box (m/s).")]
        public float matchSpeed = 2.6f;
        public float handoverSeconds = 1.4f;

        float _left;
        bool _warned;
        int _carried;
        bool[] _fed;
        float _hold;
        int _holdFor = -1;
        float _nextHint;
        bool _fanousOut, _fanousCaught;
        Vector3 _fanousHome;
        Vector3[] _felHome; Quaternion[] _felRot; bool _homesSaved;
        BoatAutopilot[] _pilots;
        BoatRental _rental;
        float _lanternDim = 0.5f, _lanternLit = 3.2f;

        protected override bool Urgent => true;

        void Reset()
        {
            missionId = "nile_suhoor"; title = "Suhoor on the Nile"; titleArabic = "سحور على النيل";
            briefing = "The suhoor kitchen boat broke down: take the jet car and bring suhoor to every felucca on the Nile before Fajr.";
            district = "Corniche, Downtown"; reputationReward = 150;
        }

        int Fed { get { int n = 0; if (_fed != null) foreach (var f in _fed) if (f) n++; return n; } }
        int Count => feluccas != null ? feluccas.Length : 0;
        string TimeLeft => "Fajr in " + StoryLevels.Clock(Mathf.Max(1f, _left));
        string NameOf(int i) => felucaNames != null && i < felucaNames.Length && !string.IsNullOrEmpty(felucaNames[i]) ? felucaNames[i] : $"felucca {i + 1}";
        Boat JetBoat => jetCar ? jetCar.GetComponent<Boat>() : null;

        void SaveHomes()
        {
            if (_homesSaved || feluccas == null) return;
            _homesSaved = true;
            _felHome = new Vector3[feluccas.Length]; _felRot = new Quaternion[feluccas.Length];
            _pilots = new BoatAutopilot[feluccas.Length];
            for (int i = 0; i < feluccas.Length; i++)
            {
                if (!feluccas[i]) continue;
                _felHome[i] = feluccas[i].transform.position; _felRot[i] = feluccas[i].transform.rotation;
                _pilots[i] = feluccas[i].GetComponent<BoatAutopilot>();
            }
            if (floatingFanous) _fanousHome = floatingFanous.position;
            if (lanterns != null && lanterns.Length > 0 && lanterns[0]) _lanternLit = Mathf.Max(_lanternLit, lanterns[0].intensity);
        }

        public override void ResetScene()
        {
            SaveHomes();
            _carried = 0; _hold = 0f; _holdFor = -1; _warned = false;
            _fanousOut = false; _fanousCaught = false;
            _fed = new bool[Count];
            if (jetCar)
            {
                _rental = jetCar.GetComponent<BoatRental>();
                if (_rental) _rental.enabled = false;                 // tonight it is Rayes Sayed's, not a rental
                if (_rentalName == null) _rentalName = jetCar.displayName;
                jetCar.displayName = "the red jet car";
                foreach (var h in StoryHeroes.All()) if (h && h.CurrentVehicle == jetCar) h.ExitVehicle();
                if (JetBoat && loadingSpot) JetBoat.ResetTo(loadingSpot.position, loadingSpot.rotation);
            }
            for (int i = 0; i < Count; i++)
            {
                var f = feluccas[i];
                if (!f) continue;
                var b = f.GetComponent<Boat>();
                if (b) b.ResetTo(_felHome[i], _felRot[i]);
                if (_pilots[i]) { _pilots[i].enabled = true; _pilots[i].next = NearestWaypoint(_pilots[i], _felHome[i]); }
                if (lanterns != null && i < lanterns.Length && lanterns[i]) lanterns[i].intensity = _lanternDim;
                if (fairyLights != null && i < fairyLights.Length) SetActive(fairyLights[i], false);
            }
            if (boxStack != null) foreach (var g in boxStack) SetActive(g, true);
            if (floatingFanous) { floatingFanous.position = _fanousHome; SetActive(floatingFanous.gameObject, false); }
        }

        static int NearestWaypoint(BoatAutopilot ap, Vector3 p)
        {
            if (ap.route == null || ap.route.Length == 0) return 0;
            int best = 0; float bd = float.MaxValue;
            for (int k = 0; k < ap.route.Length; k++) { float d = (ap.route[k] - p).sqrMagnitude; if (d < bd) { bd = d; best = k; } }
            return (best + 1) % ap.route.Length;
        }

        // ---------------- the night on the river ----------------

        protected override IEnumerator Run()
        {
            if (jetCar == null || JetBoat == null || loadingSpot == null || Count == 0)
            {
                SetStep("The Nile boats are not in this scene"); yield return Wait(2f); yield break;
            }

            // 1) Rayes Sayed and the broken kitchen boat
            SetStep("Talk to Rayes Sayed on the jet-car pontoon", rayes ? rayes.transform : loadingSpot);
            if (rayes != null)
            {
                rayes.SetContext("Tonight (25 Ramadan, about 3 am) the suhoor kitchen boat's engine died at the dock with all the suhoor boxes " +
                                 "aboard. Four feluccas full of families are out on the river waiting for suhoor before Fajr. Rayes Sayed asks the heroes " +
                                 "to take the red jet car: two boxes per trip, drive alongside each felucca slowly to hand them over.");
                yield return WaitTalk(rayes, true, 12f);
            }
            yield return Say("Rayes Sayed", "The kitchen boat's engine died - tonight of all nights! Four feluccas of families are out there waiting for their suhoor.", 5.5f);
            yield return Say("Rayes Sayed", "Take the red jet car. Two boxes a trip - come alongside each felucca, slow and steady, and pass them across. Fajr won't wait for us!", 5.5f);
            yield return Say(Nour, StoryHeroes.NourPlaying ? "I'll hand the boxes over - you match their speed, Zain. Not too fast, or the foul ends up in the Nile!"
                                                          : "Match their speed, Zain - not too fast, or the foul ends up in the Nile! I'm on the phone if you need me.", 4.5f);

            // 2) the clock starts
            _left = minutes * 60f;
            StoryEvents.Toast($"Bring suhoor to all {Count} feluccas before Fajr");
            _carried = 0;
            int lastFed = -1;
            while (Fed < Count)
            {
                if (TimeUp()) yield break;
                UpdateFanous();

                if (_carried <= 0)
                {
                    // back to the pontoon for more boxes
                    SetStepIfNew($"Load suhoor boxes at the pontoon", loadingSpot);
                    SetTarget(jetCar.Driver == null ? jetCar.transform : loadingSpot);
                    float d = StoryHeroes.Flat(jetCar.transform.position, loadingSpot.position);
                    if (jetCar.Driver == null)
                        SetStepText($"{TimeLeft}: get on the red jet car");
                    else if (d > 14f)
                        SetStepText($"{TimeLeft}: back to the pontoon for more boxes, {Mathf.RoundToInt(d / 10f) * 10} m");
                    else if (Mathf.Abs(JetBoat.Speed) > 3f)
                        SetStepText($"{TimeLeft}: slow down by the pontoon to load");
                    else
                    {
                        _hold += Time.deltaTime;
                        SetStepText($"{TimeLeft}: loading the boxes... {Mathf.RoundToInt(Mathf.Clamp01(_hold / 1.2f) * 100f)}%");
                        if (_hold >= 1.2f)
                        {
                            _hold = 0f;
                            _carried = Mathf.Min(boxesPerTrip, Count - Fed);
                            HideBoxes(_carried);
                            StoryEvents.Toast(_carried == 1 ? "1 suhoor box aboard" : $"{_carried} suhoor boxes aboard");
                            if (Fed == 0) StoryEvents.Subtitle("Rayes Sayed", "Foul, eggs, baladi bread, dates and a flask of tea in each one. Go, go!", 3.5f);
                            _stepKey = null;
                        }
                    }
                    if (d > 14f || Mathf.Abs(JetBoat.Speed) > 3f) _hold = 0f;
                    yield return null;
                    continue;
                }

                // out to the nearest hungry felucca
                int target = NearestHungry();
                if (target < 0) break;
                var fel = feluccas[target];
                SetStepIfNew($"Bring suhoor to {NameOf(target)}", fel.transform);
                SetTarget(jetCar.Driver == null ? jetCar.transform : fel.transform);
                float dist = HullDistance(jetCar.transform.position, fel);
                var rel = jetCar.Heading * JetBoat.Speed;
                var fb = fel.GetComponent<Boat>();
                if (fb) rel -= fel.Heading * fb.Speed;
                rel.y = 0f;
                bool close = dist <= handoverDistance, slow = rel.magnitude <= matchSpeed;
                if (jetCar.Driver == null)
                { _hold = 0f; SetStepText($"{TimeLeft}: get on the red jet car"); }
                else if (!close)
                {
                    _hold = 0f; _holdFor = -1;
                    SetStepText($"{TimeLeft}: {_carried} box{(_carried == 1 ? "" : "es")} aboard - bring suhoor to {NameOf(target)}, {Mathf.RoundToInt(dist / 10f) * 10} m");
                }
                else if (!slow)
                {
                    _hold = Mathf.Max(0f, _hold - Time.deltaTime);
                    SetStepText($"{TimeLeft}: too fast - slow down and match her speed");
                    if (Time.time > _nextHint) { _nextHint = Time.time + 5f; StoryEvents.Toast("Ease off - come alongside at her speed"); }
                }
                else
                {
                    if (_holdFor != target) { _holdFor = target; _hold = 0f; }
                    _hold += Time.deltaTime;
                    SetStepText($"{TimeLeft}: passing the box across... {Mathf.RoundToInt(Mathf.Clamp01(_hold / handoverSeconds) * 100f)}%");
                    if (_hold >= handoverSeconds)
                    {
                        _hold = 0f; _holdFor = -1;
                        _fed[target] = true; _carried--;
                        lastFed = target;
                        if (lanterns != null && target < lanterns.Length && lanterns[target]) StartCoroutine(LightUp(lanterns[target]));
                        if (fairyLights != null && target < fairyLights.Length) SetActive(fairyLights[target], true);
                        StoryEvents.Toast($"Suhoor delivered ({Fed}/{Count})");
                        StoryEvents.Subtitle(ThanksSpeaker(target), ThanksLine(target), 3.6f);
                        _stepKey = null;
                        if (Fed == 2 && floatingFanous && !_fanousOut) DropFanous(fel.transform);
                    }
                }
                yield return null;
            }

            // 3) everyone fed: back to the pontoon before the Adhan
            SetStep("Bring the jet car back to the pontoon", loadingSpot);
            while (true)
            {
                if (TimeUp()) yield break;
                UpdateFanous();
                SetTarget(jetCar.Driver == null ? jetCar.transform : loadingSpot);
                float d = StoryHeroes.Flat(jetCar.transform.position, loadingSpot.position);
                if (d <= 14f && Mathf.Abs(JetBoat.Speed) <= 3f) break;
                SetStepText(jetCar.Driver == null ? $"{TimeLeft}: get back on the jet car" : $"{TimeLeft}: every felucca has her suhoor - back to the pontoon, {Mathf.RoundToInt(d / 10f) * 10} m");
                yield return null;
            }
            SetStep("Suhoor on the Nile is served", null);
            yield return Say("Rayes Sayed", "Every felucca fed, and the tea still hot! Allah yekhallikom, ya shabab.", 4f);
        }

        string _stepKey;
        void SetStepIfNew(string text, Transform target)
        {
            if (_stepKey == text) return;
            _stepKey = text;
            SetStep(text, target);
        }

        /// <summary>How far a point is from a felucca's hull line (her keel from stern to bow, about 9 m).</summary>
        static float HullDistance(Vector3 p, DrivableCar fel)
        {
            var h = fel.Heading; h.y = 0f; h = h.sqrMagnitude > 1e-4f ? h.normalized : Vector3.forward;
            float half = Mathf.Max(3f, fel.Length * 0.5f - 0.5f);
            var c = fel.transform.position; c.y = 0f; p.y = 0f;
            float t = Mathf.Clamp(Vector3.Dot(p - c, h), -half, half);
            return Vector3.Distance(p, c + h * t);
        }

        int NearestHungry()
        {
            int best = -1; float bd = float.MaxValue;
            for (int i = 0; i < Count; i++)
            {
                if (_fed[i] || !feluccas[i]) continue;
                float d = StoryHeroes.Flat(jetCar.transform.position, feluccas[i].transform.position);
                if (d < bd) { bd = d; best = i; }
            }
            return best;
        }

        void HideBoxes(int n)
        {
            if (boxStack == null) return;
            for (int k = boxStack.Length - 1; k >= 0 && n > 0; k--)
                if (boxStack[k] && boxStack[k].activeSelf) { boxStack[k].SetActive(false); n--; }
        }

        static readonly string[] Speakers = { "Umm Karim (on the felucca)", "Amm Shawky (the ra'is)", "Malak, 9 (on the felucca)", "Hagg Fouad (on the felucca)" };
        static readonly string[] Thanks =
        {
            "Suhoor on a jet car! The kids will never forget this. Ramadan Kareem, ya habibi!",
            "Bravo! You came alongside like a real ra'is. Allah yebarek feek.",
            "Foul AND dates! Mama, look - the jet car brought our suhoor!",
            "Just in time - my wife was about to eat the felucca's rope. Shokran, ya shabab!",
        };
        static string ThanksSpeaker(int i) => Speakers[i % Speakers.Length];
        static string ThanksLine(int i) => Thanks[i % Thanks.Length];

        IEnumerator LightUp(Light l)
        {
            float t = 0f, from = l.intensity;
            while (t < 1.2f && l) { t += Time.deltaTime; l.intensity = Mathf.Lerp(from, _lanternLit, t / 1.2f); yield return null; }
        }

        // ---------------- the paper fanous in the river ----------------

        void DropFanous(Transform fel)
        {
            if (floatingFanous == null) return;
            _fanousOut = true;
            var p = fel.position + fel.right * 4f; p.y = _fanousHome.y;
            var w = NileWater.Instance;
            if (w && !w.IsWater(p, 1f)) p = fel.position - fel.right * 4f;
            p.y = _fanousHome.y;
            floatingFanous.position = p;
            SetActive(floatingFanous.gameObject, true);
            StoryEvents.Subtitle("Malak, 9 (on the felucca)", "My fanous! It fell in the river! Can you catch it, please?", 3.8f);
            StoryEvents.Toast($"Bonus: catch the glowing fanous drifting on the river (+{fanousBonus})");
        }

        void UpdateFanous()
        {
            if (!_fanousOut || _fanousCaught || floatingFanous == null) return;
            // the Nile flows north: the fanous drifts with the current and bobs on the ripples
            var p = floatingFanous.position;
            var next = p + Vector3.forward * 0.45f * Time.deltaTime;
            var w = NileWater.Instance;
            if (!w || w.IsWater(next, 1.5f)) p = next;
            p.y = _fanousHome.y + Mathf.Sin(Time.time * 1.8f) * 0.06f;
            floatingFanous.position = p;
            floatingFanous.Rotate(0f, 12f * Time.deltaTime, 0f, Space.World);
            if (jetCar && jetCar.Driver != null && StoryHeroes.Flat(jetCar.transform.position, p) < 4.2f)
            {
                _fanousCaught = true;
                SetActive(floatingFanous.gameObject, false);
                AddBonus(fanousBonus);
                StoryEvents.Toast($"You caught Malak's fanous! +{fanousBonus}");
                StoryEvents.Subtitle(Nour, "Got it! Dripping wet, but still glowing. Malak's going to be so happy.", 3.5f);
            }
        }

        bool TimeUp()
        {
            _left -= Time.deltaTime;
            if (_left < 60f && !_warned) { _warned = true; StoryEvents.Toast("One minute to Fajr - hurry!"); }
            if (_left > 0f) return false;
            Fail("The Fajr Adhan came before every felucca had her suhoor - try again, faster!");
            return true;
        }

        protected override void OnStop()
        {
            _hold = 0f;
        }

        string _rentalName;

        public override void OnChapterExit()
        {
            if (_rental) _rental.enabled = true;
            if (jetCar && _rentalName != null) jetCar.displayName = _rentalName;
            if (floatingFanous) SetActive(floatingFanous.gameObject, false);
        }

        // ---------------- the closing scene: the feluccas gather, the Fajr Adhan ----------------

        public override IEnumerator Outro()
        {
            yield return FadeAround(() =>
            {
                foreach (var h in StoryHeroes.All()) if (h && h.CurrentVehicle == jetCar) h.ExitVehicle();
                if (JetBoat && loadingSpot) JetBoat.ResetTo(loadingSpot.position, loadingSpot.rotation);
                for (int i = 0; i < Count; i++)
                {
                    if (!feluccas[i]) continue;
                    if (_pilots != null && _pilots[i]) _pilots[i].enabled = false;
                    var b = feluccas[i].GetComponent<Boat>();
                    if (b && outroSpots != null && i < outroSpots.Length && outroSpots[i]) b.ResetTo(outroSpots[i].position, outroSpots[i].rotation);
                    if (lanterns != null && i < lanterns.Length && lanterns[i]) lanterns[i].intensity = _lanternLit;
                    if (fairyLights != null && i < fairyLights.Length) SetActive(fairyLights[i], true);
                }
                var director = StoryDirector.Instance;
                var setup = director ? director.Setup(StoryChapter.NileSuhoor) : null;
                if (setup != null && setup.zainStart != null)
                {
                    StoryHeroes.PlaceBoth(setup.zainStart, setup.nourStart);
                    foreach (var h in StoryHeroes.All())
                    {
                        var cam = h && h.cameraTransform ? h.cameraTransform.GetComponent<Players.ThirdPersonCamera>() : null;
                        if (cam) cam.LookYaw(setup.zainStart.eulerAngles.y, -3f);
                    }
                }
            }, 0.6f, 0.5f);
            yield return Say("Rayes Sayed", "Look at them - every felucca lit up, every family fed. My grandfather ran suhoor on this river, and tonight you saved it.", 5f);
            yield return Say("Muezzin (from the Corniche mosques)", "Allahu akbar, Allahu akbar... (the Fajr Adhan rolls over the Nile)", 4.5f);
            yield return Say(Nour, StoryHeroes.NourPlaying ? "Suhoor on a jet car. Nobody at SUTech is going to believe us." : "Suhoor on a jet car, Zain. Nobody at SUTech is going to believe us.", 4f);
            yield return Say("Zain", "Four more nights of Ramadan. Then Eid!", 3f);
            StoryEvents.Toast("Four nights later - the last night of Ramadan...");
            yield return Wait(1.2f);
        }
    }
}
