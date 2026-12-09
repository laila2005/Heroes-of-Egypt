using System.Collections;
using HeroesOfEgypt.Story;
using UnityEngine;

namespace HeroesOfEgypt.Missions
{
    /// <summary>
    /// THE LANTERN WORKSHOP (ورشة الفوانيس) - night of 1 Ramadan, Taht el-Rab', just outside Bab Zuweila.
    /// Amm Hassan, a third-generation fanous maker, teaches the heroes to make a lantern from tin and coloured glass (a crafting
    /// mini-game: shape, glass panels, soldering, light). The finished fanous stays on the bench lit with the chosen colours and
    /// is remembered for the next chapter: a gift for Zain's little sister Salma.
    /// </summary>
    public class LanternWorkshopMission : StoryMission
    {
        public StoryNpc lanternMaker;
        public StoryInteractable bench;
        [Tooltip("The finished fanous on the bench (hidden until made). Its glass is tinted with the chosen colours.")]
        public GameObject finishedLantern;
        public Light finishedLight;

        LanternCraftUI.Result _result;

        void Reset()
        {
            missionId = "lantern_workshop"; title = "The Lantern Workshop"; titleArabic = "ورشة الفوانيس";
            briefing = "Learn to make a fanous from tin and coloured glass with Amm Hassan in Taht el-Rab'.";
            district = "Islamic Cairo"; reputationReward = 70;
        }

        /// <summary>Stars by precision: a flawless fanous (no bad joints) = 3, one miss = 2, otherwise 1.</summary>
        public override int EvaluateStars(float seconds)
        {
            if (_result == null) return base.EvaluateStars(seconds);          // skipped (F9)
            return _result.misses == 0 ? 3 : _result.misses <= 1 ? 2 : 1;
        }

        public override void ResetScene()
        {
            _result = null;
            if (lanternMaker) lanternMaker.openingLine = StoryPersonas.Get(lanternMaker.npcId)?.opening;
            SetActive(finishedLantern, false);
            if (finishedLight) finishedLight.enabled = false;
            if (bench) { bench.usable = false; bench.ResetUses(); }
        }

        const string AfterLine = "Ahlan ya abtal! How is Salma's fanous? Tell her Amm Hassan says Ramadan Kareem.";

        public override void ApplyCompletedState()
        {
            if (lanternMaker) lanternMaker.openingLine = AfterLine;
            if (!StoryMemory.HasLantern) return;
            ShowLantern(System.Array.IndexOf(LanternCraftUI.Shapes, StoryMemory.LanternShape), StoryMemory.LanternGlassIndices());
        }

        protected override IEnumerator Run()
        {
            LanternCraftUI.StageChanged += OnStage;
            LanternCraftUI.Soldered += OnSolder;
            if (lanternMaker) lanternMaker.SetContext("Night of 1 Ramadan. The heroes came to his workshop to make a fanous for Zain's little sister Salma.");

            SetStep("Find Amm Hassan's workshop in Taht el-Rab', just outside Bab Zuweila", lanternMaker ? lanternMaker.transform : null);
            yield return WaitTalk(lanternMaker);
            yield return Say(lanternMaker, "Come, come to the bench. Tin, glass, fire and patience - that's all a fanous needs.", 4f);

            // the crafting mini-game (can be left and reopened)
            if (bench) bench.usable = true;
            while (_result == null)
            {
                SetStep("Make a fanous at Amm Hassan's workbench", bench ? bench.transform : null);
                if (bench) yield return WaitUsed(bench);
                bool closed = false;
                LanternCraftUI.Open(r => { _result = r; closed = true; }, () => closed = true);
                while (!closed) yield return null;
                if (_result == null) StoryEvents.Toast("Come back to the bench when you're ready.");
            }
            if (bench) bench.usable = false;
            SetStep("Show Amm Hassan your fanous", lanternMaker ? lanternMaker.transform : null);

            StoryMemory.LanternShape = LanternCraftUI.Shapes[Mathf.Clamp(_result.shape, 0, LanternCraftUI.Shapes.Length - 1)];
            StoryMemory.LanternGlass = string.Join(",", _result.glass);
            ShowLantern(_result.shape, _result.glass);
            if (_result.misses == 0) AddBonus(20);

            yield return Say(lanternMaker, $"Mashallah! A {StoryMemory.LanternShape} with {LanternCraftUI.Describe(_result.glass)} glass." +
                                           (_result.misses == 0 ? " Not one bad joint - you have the hands of a real sanay'i, a craftsman!" : " A little crooked here and there... that's how you know it's handmade!"), 5f);
            yield return Say("Zain", "It's for my little sister Salma. She's crazy about fawanees.", 3.5f);
            yield return Say(lanternMaker, "Then tell her: this fanous was made by heroes, under a gate nine hundred years old.", 4.5f);
            if (lanternMaker) lanternMaker.openingLine = AfterLine;
        }

        void OnStage(int s)
        {
            switch (s)
            {
                case 1: if (lanternMaker) lanternMaker.Say("Good choice. Now the glass - every panel its own colour.", 3f); break;
                case 2: if (lanternMaker) lanternMaker.Say("Careful, the iron is hot! Touch the joint only when it's right on the mark.", 3.5f); break;
                case 4: if (lanternMaker) lanternMaker.Say("Ya salam... look how it throws colours on the wall!", 3f); break;
            }
        }

        void OnSolder(bool ok)
        {
            if (!ok && lanternMaker) lanternMaker.Say("Shwaya shwaya - slowly, slowly. Again!", 2f);
        }

        void ShowLantern(int shape, int[] glass)
        {
            if (finishedLantern == null) return;
            finishedLantern.SetActive(true);
            TintLantern(finishedLantern, glass);
            if (finishedLight)
            {
                finishedLight.enabled = true;
                finishedLight.color = MixColour(glass);
            }
        }

        /// <summary>Colour the fanous glass (materials named *Glass*) with the chosen panels, in turn.</summary>
        public static void TintLantern(GameObject lantern, int[] glass)
        {
            if (lantern == null || glass == null || glass.Length == 0) return;
            int k = 0;
            foreach (var r in lantern.GetComponentsInChildren<Renderer>(true))
            {
                var mats = r.materials;                    // instances: the shared asset stays untouched
                bool changed = false;
                foreach (var m in mats)
                {
                    if (m == null || m.name.IndexOf("Glass", System.StringComparison.OrdinalIgnoreCase) < 0) continue;
                    int g = glass[k++ % glass.Length];
                    if (g < 0 || g >= LanternCraftUI.GlassColors.Length) continue;
                    var c = LanternCraftUI.GlassColors[g];
                    if (m.HasProperty("_BaseColor")) { var b = c; b.a = m.GetColor("_BaseColor").a; m.SetColor("_BaseColor", b); }
                    if (m.HasProperty("_Color")) m.SetColor("_Color", c);
                    if (m.HasProperty("_EmissionColor")) { m.EnableKeyword("_EMISSION"); m.SetColor("_EmissionColor", c * 2.2f); }
                    changed = true;
                }
                if (changed) r.materials = mats;
            }
        }

        public static Color MixColour(int[] glass)
        {
            if (glass == null || glass.Length == 0) return new Color(1f, 0.75f, 0.4f);
            Color sum = Color.black; int n = 0;
            foreach (var g in glass) if (g >= 0 && g < LanternCraftUI.GlassColors.Length) { sum += LanternCraftUI.GlassColors[g]; n++; }
            if (n == 0) return new Color(1f, 0.75f, 0.4f);
            var c = sum / n;
            return Color.Lerp(c, new Color(1f, 0.8f, 0.5f), 0.35f);
        }

        protected override void OnStop()
        {
            LanternCraftUI.StageChanged -= OnStage;
            LanternCraftUI.Soldered -= OnSolder;
        }

        public override IEnumerator Outro()
        {
            yield return Say(lanternMaker, "Ramadan Kareem ya abtal. Come back in the last ten nights - I'll teach you the big Farouk one.", 4f);
            yield return Say(Nour, "Tomorrow: your ambulance shift, then Iftar at your place. Your mum already sent me three voice notes.", 4f);
            StoryEvents.Toast("The next day, 2 Ramadan - Downtown Cairo");
            yield return Wait(1.5f);
        }
    }
}
