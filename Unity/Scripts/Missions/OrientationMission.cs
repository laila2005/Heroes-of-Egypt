using System.Collections;
using System.Collections.Generic;
using HeroesOfEgypt.Players;
using HeroesOfEgypt.Story;
using HeroesOfEgypt.World;
using UnityEngine;
using UnityEngine.AI;

namespace HeroesOfEgypt.Missions
{
    /// <summary>
    /// ORIENTATION DAY (يوم التعارف) - SUTech, Cairo-Ismailia Desert Road, Sunday 4 October 2026, morning. The tutorial:
    /// walk to Yara and talk (Interact); the wind blows the new student's welcome pack across the plaza, so run and jump
    /// to grab its three pieces; sit (Interact on a chair); meet your teammate; and Dr. Mai Salem puts the
    /// Cybersecurity student (Zain) and the Computer Science &amp; AI student (Nour) in the same first-year team: Team 7.
    /// In single player a stand-in Nour waits by the palms; when a second player joins, the real Nour takes over.
    /// </summary>
    public class OrientationMission : StoryMission
    {
        public StoryNpc guide;          // Yara, the Orientation Day volunteer
        public StoryNpc professor;      // Dr. Mai Salem
        public StoryNpc nourStandIn;    // Nour as a character when nobody plays her
        [Tooltip("Zain as a character, for when the player picked Nour (she leads) and nobody plays him.")]
        public StoryNpc zainStandIn;

        /// <summary>The teammate standing by the palm trees when nobody plays them: Nour, or Zain when Nour leads.</summary>
        StoryNpc StandIn => StoryText.LeadIsNour && zainStandIn ? zainStandIn : nourStandIn;
        public Transform welcomeDesk;
        public Seat[] chairs;
        [Tooltip("Seconds before a control step (run, jump) is skipped if the player does not try it.")]
        public float stepTimeout = 35f;

        // the welcome pack the wind scatters over the plaza (built at runtime, cleared when the level stops)
        readonly List<WelcomePackItem> _pack = new List<WelcomePackItem>();
        Transform _packRoot;

        void Reset()
        {
            missionId = "orientation"; title = "Orientation Day"; titleArabic = "يوم التعارف";
            briefing = "Your first day at SUTech: find your way around and meet your project teammate.";
            district = "SUTech"; reputationReward = 20;
        }

        public override void ResetScene() { SyncStandIn(); ClearPack(); }

        /// <summary>The tutorial keeps to one goal at a time: no street deed pops up with a second gold marker.</summary>
        protected override bool Urgent => true;

        protected override void OnStop() => ClearPack();

        void ClearPack()
        {
            if (_packRoot) Destroy(_packRoot.gameObject);
            _packRoot = null;
            _pack.Clear();
        }

        void SyncStandIn()
        {
            var standIn = StandIn;
            if (nourStandIn) SetActive(nourStandIn.gameObject, nourStandIn == standIn && !StoryHeroes.NourPlaying);
            if (zainStandIn) SetActive(zainStandIn.gameObject, zainStandIn == standIn && !StoryHeroes.NourPlaying);
        }

        protected override IEnumerator Run()
        {
            ClearPack();
            var desk = guide ? guide.transform : welcomeDesk;

            // 1) Yara calls the new student over: follow the gold marker
            SetStep("Walk to Yara at the welcome desk - follow the gold marker  (move: WASD / left stick, look: mouse / right stick)", desk);
            StoryEvents.Toast("Move: WASD or left stick.  Look around: mouse or right stick.");
            if (guide) { guide.Wave(); StoryEvents.Subtitle(guide.DisplayName, "Ahlan! First-years - over here, at the welcome desk!", 3.5f); }
            if (desk) { while (!StoryHeroes.AnyWithin(desk.position, 4.5f)) { SyncStandIn(); yield return null; } }

            // 2) talk
            SetStep("Talk to Yara: stand next to her and press E (gamepad: X)", desk);
            if (guide) guide.SetContext("Orientation Day. She welcomes the first-years, hands out welcome packs, and points them to the cafeteria chairs and to Dr. Mai Salem.");
            yield return WaitTalk(guide);

            // 3) the welcome pack: a gust scatters it over the plaza - run and jump to grab the three pieces
            SpawnPack(desk ? desk.position : StoryHeroes.Zain.transform.position);
            if (guide) StoryEvents.Subtitle(guide.DisplayName, "Your welcome pack - oh no, the wind! Your student ID, the campus map and your SUTech cap are flying across the plaza. Quick, grab them!", 5.5f);
            StoryEvents.Toast("Run: hold Left Shift (gamepad: press the left stick).  Jump: Space (gamepad: A).");
            bool ranOnce = false, jumpedOnce = false, hinted = false;
            int got = -1;
            float huntStart = Time.time;
            while (true)
            {
                // never a soft lock: a hint after 40 s, and after 75 s Yara catches the rest of the pack herself
                float huntAge = Time.time - huntStart;
                if (!hinted && huntAge > 40f) { hinted = true; StoryEvents.Toast("The glowing pieces are close to Yara's welcome desk - follow the gold marker"); }
                if (huntAge > 75f)
                {
                    var anyHero = StoryHeroes.Zain ? StoryHeroes.Zain : (StoryHeroes.All().Count > 0 ? StoryHeroes.All()[0] : null);
                    foreach (var it in _pack) if (it != null && !it.Taken && anyHero) it.Interact(anyHero);
                    if (guide) StoryEvents.Subtitle(guide.DisplayName, "Here - I caught the rest for you!", 3f);
                }
                int n = 0; WelcomePackItem next = null; float best = float.MaxValue;
                foreach (var it in _pack)
                {
                    if (it == null || it.Taken) { n++; continue; }
                    StoryHeroes.Nearest(it.transform.position, out float d);
                    if (d < best) { best = d; next = it; }
                }
                if (n != got)
                {
                    if (got >= 0 && n < _pack.Count) StoryEvents.Toast($"Got it! {n} of {_pack.Count}");
                    got = n;
                    if (next == null) break;
                    if (n == 0) SetStep($"Grab your welcome pack: {_pack.Count} glowing pieces on the plaza  (run: hold Left Shift / left stick, jump: Space / A)", next.transform);
                    else SetStepText($"Grab your welcome pack: {n} of {_pack.Count}  (run: hold Left Shift / left stick, jump: Space / A)");
                }
                SetTarget(next ? next.transform : null);
                foreach (var h in StoryHeroes.All())
                {
                    if (!ranOnce && h.CurrentSpeed >= h.sprintSpeed * 0.9f) { ranOnce = true; StoryEvents.Toast("That's running! It uses energy (the orange bar) - sit down or eat to get it back."); }
                    if (!jumpedOnce && StoryHeroes.ActionPressed(h, "Jump")) { jumpedOnce = true; StoryEvents.Toast("Nice jump!"); }
                }
                SyncStandIn();
                yield return null;
            }
            StoryEvents.Toast("Welcome pack complete: student ID, campus map and SUTech cap!");
            if (guide) StoryEvents.Subtitle(guide.DisplayName, "Mabrouk - now you're officially a SUTech student! Rest at the cafeteria; Dr. Mai Salem announces the teams soon.", 4.5f);
            yield return Wait(1.5f);

            // 4) sit
            Transform chair = chairs != null && chairs.Length > 0 && chairs[0] ? chairs[0].transform : null;
            SetStep("Take a seat at the cafeteria tables: walk to a chair and press E (gamepad: X)", chair);
            while (!AnyHeroSeated()) yield return null;
            StoryEvents.Toast("Sitting restores energy. Move or press Interact to stand up.");
            yield return Wait(2f);

            // 5) the teammate
            SyncStandIn();
            if (StoryHeroes.NourPlaying)
            {
                var z = StoryHeroes.Zain; var n = StoryHeroes.Nour;
                SetStep("Meet your teammate: Zain and Nour, walk over to each other", n ? n.transform : null);
                while (z != null && n != null && StoryHeroes.Flat(z.transform.position, n.transform.position) > 3f) { z = StoryHeroes.Zain; n = StoryHeroes.Nour; yield return null; }
                yield return Say("Zain", "Hi! Zain, Cybersecurity. From Downtown - Talaat Harb Square.", 3.5f);
                yield return Say("Nour", "Nour, Computer Science & AI, from Alexandria. I build smart things... so I'll need someone to stop people hacking them.", 4.5f);
                yield return Say("Zain", "Deal. You make it smart, I make it safe.", 3f);
            }
            else if (StandIn)
            {
                SetStep(StoryText.LeadIsNour ? "Say hi to the student by the palm trees: press E next to him" : "Say hi to the student by the palm trees: press E next to her", StandIn.transform);
                yield return WaitTalk(StandIn);
            }

            // 6) the teams
            SetStep("Dr. Mai Salem is announcing the teams: go to her by the main entrance and press E", professor ? professor.transform : null);
            if (professor) professor.SetContext("Orientation Day: she announces that Zain (Cybersecurity) and Nour (CS & AI) are Team 7.");
            yield return WaitTalk(professor, true, 12f);
            yield return Say(professor, "Team 7: Zain, Cybersecurity, and Nour, Computer Science & AI. One of you builds smart systems, the other keeps them safe.", 5f);
            yield return Say(professor, "Your first-year project: something that helps people in an emergency. Small, working, useful. I want a demo in June!", 5f);
        }

        /// <summary>Three pieces of the welcome pack on the plaza, along the walks the level takes next: towards the
        /// cafeteria chairs, the palm trees (the teammate) and the main entrance (Dr. Mai Salem). Each one is on the
        /// walkable paving, a straight walk from the desk, in plain view.</summary>
        void SpawnPack(Vector3 centre)
        {
            ClearPack();
            _packRoot = new GameObject("WelcomePack (Orientation)").transform;
            _packRoot.SetParent(transform, false);
            var names = new[] { "student ID", "campus map", "SUTech cap" };
            var shapes = new[] { WelcomePackItem.Shape.Card, WelcomePackItem.Shape.Map, WelcomePackItem.Shape.Cap };
            Vector3 c = NavMesh.SamplePosition(centre, out var ch, 4f, NavMesh.AllAreas) ? ch.position : centre;
            var anchors = new List<Vector3>();
            if (chairs != null && chairs.Length > 0 && chairs[0]) anchors.Add(chairs[0].transform.position);
            if (StandIn) anchors.Add(StandIn.transform.position);
            if (professor) anchors.Add(professor.transform.position);
            var path = new NavMeshPath();
            for (int i = 0; i < names.Length; i++)
            {
                Vector3? spot = null;
                if (i < anchors.Count)
                {
                    var a = anchors[i];
                    var side = Vector3.Cross(Vector3.up, (a - c).normalized);
                    foreach (float f in new[] { 0.5f, 0.35f, 0.65f, 0.25f })
                        foreach (float s in new[] { 0f, 2f, -2f })
                        {
                            if (spot != null) break;
                            var p = Vector3.Lerp(c, a, f) + side * s;
                            if (StoryHeroes.Flat(c, p) < 4f) continue;
                            if (!NavMesh.SamplePosition(p, out var hit, 1.5f, NavMesh.AllAreas)) continue;
                            var q = hit.position;
                            if (Mathf.Abs(q.y - c.y) > 1.2f || Blocked(q + Vector3.up * 1.05f, 0.4f)) continue;
                            if (!NavMesh.CalculatePath(c, q, NavMesh.AllAreas, path) || path.status != NavMeshPathStatus.PathComplete) continue;
                            if (PathLength(path) > StoryHeroes.Flat(c, q) * 1.35f + 2f) continue;
                            // the walking map ignores thin railings: also nothing solid in between, at knee and chest height
                            if (!ClearLine(c, q, 0.5f) || !ClearLine(c, q, 1.05f)) continue;
                            spot = q;
                        }
                }
                // no anchor (or nothing fitted): a few metres from the desk, on the way the anchors are not
                for (int tries = 0; tries < 40 && spot == null; tries++)
                {
                    var p = c + Quaternion.Euler(0f, i * 120f + Random.Range(-40f, 40f), 0f) * Vector3.forward * Random.Range(4f, 9f);
                    if (!NavMesh.SamplePosition(p, out var hit, 1.5f, NavMesh.AllAreas)) continue;
                    var q = hit.position;
                    if (Mathf.Abs(q.y - c.y) > 1.2f || Blocked(q + Vector3.up * 1.05f, 0.4f)) continue;
                    if (!NavMesh.CalculatePath(c, q, NavMesh.AllAreas, path) || path.status != NavMeshPathStatus.PathComplete) continue;
                    if (PathLength(path) > StoryHeroes.Flat(c, q) * 1.35f + 2f) continue;
                    if (!ClearLine(c, q, 0.5f) || !ClearLine(c, q, 1.05f)) continue;
                    spot = q;
                }
                var at = spot ?? c + Quaternion.Euler(0f, i * 120f, 0f) * Vector3.forward * 3f;
                _pack.Add(WelcomePackItem.Create(names[i], shapes[i], at, _packRoot));
                Debug.Log($"[HoE Story] Orientation: welcome pack {names[i]} at {at} ({StoryHeroes.Flat(c, at):0} m from the desk{(spot == null ? ", fallback" : "")})");
            }
        }

        static bool ClearLine(Vector3 from, Vector3 to, float height)
        {
            var dir = to - from; dir.y = 0f;
            float len = dir.magnitude;
            if (len < 2f) return true;
            dir /= len;
            var a = from + Vector3.up * height + dir * 1.5f;                                   // past the desk and Yara
            var hits = Physics.SphereCastAll(a, 0.25f, dir, len - 1.5f, ~0, QueryTriggerInteraction.Ignore);
            foreach (var h in hits) if (!IsPerson(h.collider) && h.collider.gameObject.name != "WelcomePack") return false;
            return true;
        }

        static bool IsPerson(Collider c) => c && (c is CharacterController || c.attachedRigidbody || c.GetComponentInParent<HeroController>() || c.GetComponentInParent<AI.Pedestrian>() || c.GetComponentInParent<StoryNpc>());

        static bool Blocked(Vector3 p, float r)
        {
            foreach (var c in Physics.OverlapSphere(p, r, ~0, QueryTriggerInteraction.Ignore)) if (!IsPerson(c)) return true;
            return false;
        }

        static float PathLength(NavMeshPath p)
        {
            float len = 0f;
            for (int i = 1; i < p.corners.Length; i++) len += Vector3.Distance(p.corners[i - 1], p.corners[i]);
            return len;
        }

        bool AnyHeroSeated()
        {
            foreach (var h in StoryHeroes.All()) if (h.CurrentSeat != null) return true;
            return false;
        }

        public override IEnumerator Outro()
        {
            yield return Say(Nour, "Team 7... I have a feeling this is going to be a big project.", 3.5f);
            yield return Say("Zain", "Yalla, the bus back to Cairo leaves at 4. Ramadan is in four months - come see Islamic Cairo with me.", 4.5f);
            StoryEvents.Toast("Four months later... the eve of Ramadan");
            yield return Wait(1.5f);
        }
    }
}
