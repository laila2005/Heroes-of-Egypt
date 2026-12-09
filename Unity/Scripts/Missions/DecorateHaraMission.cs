using System.Collections;
using HeroesOfEgypt.Core;
using HeroesOfEgypt.Players;
using HeroesOfEgypt.Seasons;
using HeroesOfEgypt.Story;
using UnityEngine;

namespace HeroesOfEgypt.Missions
{
    /// <summary>
    /// DECORATE THE HARA (زينة الحارة) - eve of Ramadan, Sunday 7 February 2027, a hara off El-Moez Street by Al-Ghouri.
    /// Zain's cousin Mido (15) and the neighbourhood kids hang foil garlands, bunting, string lights and the big fanous across
    /// their alley, like in the real photos: the kids climb the wooden ladders, the heroes hold them steady (a second hero
    /// nearby passes the garland up and makes it faster). Farida lets the players choose the first garland. Each spot lights up
    /// as it is finished and the afternoon moves toward sunset; in the evening Dar al-Ifta announces the crescent: Ramadan Kareem!
    /// </summary>
    public class DecorateHaraMission : StoryMission
    {
        public StoryNpc mido, farida, yassin;
        public DecorationSpot[] spots;
        [Tooltip("Lights that switch on with the decorations in the evening.")]
        public Light[] eveningLights;
        [Tooltip("Game minutes the afternoon moves on per finished spot.")]
        public float minutesPerSpot = 14f;

        Vector3[] _kidHome; Quaternion[] _kidRot;
        bool _holding;

        void Reset()
        {
            missionId = "decorate_hara"; title = "Decorate the Hara"; titleArabic = "زينة الحارة";
            briefing = "Help Mido and the kids decorate their alley for the first night of Ramadan.";
            district = "Islamic Cairo"; reputationReward = 60;
        }

        StoryNpc[] Kids => new[] { mido, farida, yassin };

        void Awake()
        {
            var kids = Kids;
            _kidHome = new Vector3[kids.Length]; _kidRot = new Quaternion[kids.Length];
            for (int i = 0; i < kids.Length; i++)
                if (kids[i]) { _kidHome[i] = kids[i].transform.position; _kidRot[i] = kids[i].transform.rotation; }
            // the string lights should make the alley glow at night, not just dot it
            if (eveningLights != null)
                foreach (var l in eveningLights) if (l) { l.intensity *= eveningBoost; l.range *= 1.35f; }
        }

        [Tooltip("Multiplies the evening lights' intensity at runtime.")]
        public float eveningBoost = 2.4f;

        public override void ResetScene()
        {
            if (mido) { mido.openingLine = StoryPersonas.Get(mido.npcId)?.opening; mido.lookAtHeroes = true; }
            var kids = Kids;
            for (int i = 0; i < kids.Length; i++)
                if (kids[i] && _kidHome != null) kids[i].Warp(_kidHome[i], _kidRot[i].eulerAngles.y);
            if (spots != null) foreach (var s in spots) if (s) { s.HideAll(); s.HoldRequested -= OnHold; }
            if (eveningLights != null) foreach (var l in eveningLights) if (l) l.enabled = false;
            _holding = false;
        }

        const string AfterLine = "Did you see our hara at night? The most beautiful in El-Ghouriya - thanks to you!";

        public override void ApplyCompletedState()
        {
            if (mido) mido.openingLine = AfterLine;
            if (spots == null) return;
            int g = Mathf.Max(0, StoryMemory.GarlandChoice);
            for (int i = 0; i < spots.Length; i++) if (spots[i]) spots[i].Reveal(spots[i].HasChoice ? g : 0, true);
            if (eveningLights != null) foreach (var l in eveningLights) if (l) l.enabled = true;
        }

        DecorationSpot _requested; HeroController _requestHero;
        void OnHold(DecorationSpot s, HeroController h) { if (!_holding) { _requested = s; _requestHero = h; } }

        protected override IEnumerator Run()
        {
            if (spots == null || spots.Length == 0) { SetStep("Talk to Mido", mido ? mido.transform : null); yield return WaitTalk(mido); yield break; }
            foreach (var s in spots) if (s) s.HoldRequested += OnHold;

            // 1) meet the kids
            SetStep("Find your cousin Mido in the hara off El-Moez Street", mido ? mido.transform : null);
            if (mido) mido.SetContext("Eve of Ramadan. The heroes just arrived to help decorate the hara. The plan: first a garland across the alley (Farida picks the colour), then the big fanous on a string of lights in the middle.");
            yield return WaitTalk(mido);
            yield return Say(farida, spots != null && spots.Length > 2
                ? $"I made the plan! {spots.Length} spots across the alley - and the BIG fanous in the middle."
                : "I made the plan! First a garland across the alley - then the BIG fanous in the middle, on a string of lights.", 4f);
            yield return Say(mido, "You hold the ladder, I climb. Mama's rule: nobody climbs without someone holding the ladder!", 4.5f);

            // 2) the spots, one after another, from the start of the alley to the big fanous in the middle
            for (int i = 0; i < spots.Length; i++)
            {
                var spot = spots[i];
                if (spot == null) continue;
                spot.Ready = true;
                _requested = null;
                SetStep($"Hold the ladder for Mido: {spot.label} ({i + 1}/{spots.Length})", spot.holdSpot ? spot.holdSpot : spot.transform);
                if (mido && spot.holdSpot) mido.WalkTo(spot.holdSpot.position + spot.holdSpot.right * 1.2f, 2.4f);
                while (_requested != spot) { if (_requested != null && _requested != spot) _requested = null; yield return null; }
                var hero = _requestHero;

                int variant = 0;
                if (spot.HasChoice)
                {
                    bool chosen = false;
                    StoryChoiceUI.Show("Farida: \"Which one goes first?\"", "The first garland sets the look of the whole hara.",
                                       spot.variantNames != null && spot.variantNames.Length == spot.variants.Length ? spot.variantNames : new[] { "Gold & red foil", "All-gold foil", "Colourful bunting", "Warm fairy lights" },
                                       k => { variant = k; chosen = true; });
                    while (!chosen) yield return null;
                    StoryMemory.GarlandChoice = variant;
                    yield return Say(farida, variant switch
                    {
                        0 => "Gold and red, the classic! Like the old pictures of El-Moez.",
                        1 => "All gold... fancy! Like a palace.",
                        2 => "Bunting! Every colour - happy, happy, happy!",
                        _ => "Fairy lights! At night it will look like stars over the alley.",
                    }, 3f);
                }
                yield return HoldTheLadder(spot, hero, variant, i);
                AdvanceAfternoon();
                StoryEvents.Toast($"Decorations {i + 1}/{spots.Length}");
            }

            // 3) done: back down, cheers
            if (mido) mido.Warp(_kidHome[0], _kidRot[0].eulerAngles.y);
            yield return Say(yassin, "Mido! Mido! It's the most beautiful hara in El-Ghouriya!", 3.5f);
            yield return Say(mido, "Ya 'amm, it's PERFECT. Shokran ya Zain - wait until the lights come on tonight.", 4f);
        }

        IEnumerator HoldTheLadder(DecorationSpot spot, HeroController hero, int variant, int index)
        {
            _holding = true;
            spot.Working = true;
            if (hero != null && spot.holdSpot != null) StoryHeroes.Place(hero, spot.holdSpot.position, spot.holdSpot.rotation);
            if (hero != null) hero.InputLocked = true;
            // Mido climbs
            if (mido && spot.climbSpot) { mido.StopWalking(); mido.lookAtHeroes = false; mido.Warp(spot.climbSpot); }
            string[] quips =
            {
                "Hold it steady... steady... ya salam, you're a wall!",
                "Pass me the end - no, the OTHER end. Tamam!",
                "Don't look up, just hold. I'm tying the knot... done!",
                "Higher, higher... the neighbours on the second floor are cheering!",
                "The big fanous! Careful, it's Hagg Abdo's gift - if it breaks, he'll never forgive us!",
            };
            float done = 0f, said = 0f;
            while (done < spot.workSeconds)
            {
                int helpers = StoryHeroes.CountWithin(spot.transform.position, 6f);
                done += Time.deltaTime * (helpers >= 2 ? 1.6f : 1f);
                int pct = Mathf.RoundToInt(100f * done / spot.workSeconds);
                SetStepText($"Hold the ladder steady: {spot.label} {pct}%" + (helpers < 2 && StoryHeroes.Count > 1 ? "  (the other hero can pass the garland up: faster!)" : ""));
                if (done > spot.workSeconds * 0.35f && said < 1f)
                {
                    said = 1f;
                    if (mido) mido.Say(quips[Mathf.Min(index, quips.Length - 1)], 3f);
                }
                yield return null;
            }
            spot.Reveal(variant);
            if (mido) mido.lookAtHeroes = true;
            if (mido && spot.holdSpot) mido.Warp(spot.holdSpot.position + spot.holdSpot.right * 1.2f, spot.holdSpot.eulerAngles.y + 180f);
            if (hero != null) hero.InputLocked = false;
            _holding = false;
        }

        void AdvanceAfternoon()
        {
            var c = GameClock.Instance;
            if (c == null) return;
            // keep the afternoon walking toward sunset, but finish in the golden light before Maghrib
            float target = c.Hour + minutesPerSpot / 60f;
            float latest = c.Today.Maghrib - 0.15f;
            if (target > latest) target = Mathf.Max(c.Hour, latest);
            if (target > c.Hour) c.SetHour(target);
        }

        protected override void OnStop()
        {
            if (spots != null) foreach (var s in spots) if (s) s.HoldRequested -= OnHold;
            _holding = false;
        }

        public override IEnumerator Outro()
        {
            // that evening: the lights are on, and Dar al-Ifta announces the crescent
            yield return FadeAround(() =>
            {
                var c = GameClock.Instance;
                if (c != null) c.SetHour(c.Today.Maghrib + 1.4f);
                // every decoration is up (also after a skip), the lights are on, and the heroes look up at the big fanous
                if (spots != null)
                    foreach (var s in spots) if (s && !s.Done) s.Reveal(s.HasChoice ? Mathf.Max(0, StoryMemory.GarlandChoice) : 0, true);
                if (eveningLights != null) foreach (var l in eveningLights) if (l) l.enabled = true;
                ShowTheHara();
            }, 0.8f, 0.8f);
            StoryEvents.Toast("That evening...");
            yield return Wait(1.5f);
            yield return Say(yassin, "Shoof! Look! Everything is shining!", 3f);
            yield return Say(farida, "Shhh! Hagg Abdo turned up the TV in his shop - Dar al-Ifta!", 3.5f);
            yield return Say("TV", "(Dar al-Ifta announces that the crescent of Ramadan has been sighted: tomorrow, Monday 8 February, is the first day of Ramadan.)", 6f);
            // from tonight it is Ramadan: the city's decorations light up (the season follows the date again in the next chapter)
            if (SeasonManager.Instance != null) SeasonManager.Instance.SetMode(SeasonManager.Mode.ForceRamadan);
            yield return Say("The kids", "RAMADAN KAREEM!", 2.5f);
            yield return Say("Zain", "Allahu akram! Kol sana wentom tayebeen, ya wlad.", 3.5f);
            yield return Say(Nour, "Our first Ramadan as a team... and it starts with the most beautiful hara in Cairo.", 4f);
            if (mido) mido.openingLine = AfterLine;
        }

        /// <summary>The evening payoff: the heroes stand by the first ladder facing down the alley, so the garland and the
        /// big fanous on its string of lights fill the screen, and each player's camera tilts up at them.</summary>
        void ShowTheHara()
        {
            if (spots == null || spots.Length == 0) return;
            var first = spots[0]; var last = spots[spots.Length - 1];
            if (!first || !last) return;
            Vector3 stand = first.holdSpot ? first.holdSpot.position : first.transform.position;
            Vector3 fanous = last.transform.position;
            Vector3 dir = fanous - stand; dir.y = 0f;
            if (dir.sqrMagnitude < 1f) return;
            var face = Quaternion.LookRotation(dir.normalized);
            Vector3 right = face * Vector3.right;
            int k = 0;
            foreach (var h in StoryHeroes.All())
            {
                StoryHeroes.Place(h, stand + right * (k == 0 ? -0.7f : 0.7f), face);
                var cam = h.cameraTransform ? h.cameraTransform.GetComponent<ThirdPersonCamera>() : null;
                if (cam) cam.LookYaw(face.eulerAngles.y, -6f);
                k++;
            }
        }
    }
}
