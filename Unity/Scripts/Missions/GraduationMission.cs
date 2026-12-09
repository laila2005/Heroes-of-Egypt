using System.Collections;
using System.Collections.Generic;
using HeroesOfEgypt.AI;
using HeroesOfEgypt.Players;
using HeroesOfEgypt.Story;
using UnityEngine;

namespace HeroesOfEgypt.Missions
{
    /// <summary>
    /// THE GRADUATION PROJECT (مشروع التخرج) - SUTech, June 2030, four years after Orientation Day. Zain and Nour present
    /// "Sanad", a smart and safe rescue network for Egyptian neighbourhoods that grew out of their first Ramadan, to a panel:
    /// Dr. Mai Salem (CS &amp; AI, chair), Dr. Hesham Fawzy (Cybersecurity) and Eng. Rania Fathy (external examiner).
    /// The examiners are talking AI characters: they ask real questions, the players type answers (or pick one), and after a
    /// couple of answers each the panel gives its verdict. A meta wink: it mirrors the real presentation of this game.
    /// </summary>
    public class GraduationMission : StoryMission
    {
        [Tooltip("Chair first (gives the verdict), then the other examiners in the order they ask.")]
        public StoryNpc[] panel;
        public Transform presentSpot;
        public int answersPerExaminer = 2;

        readonly Dictionary<StoryNpc, int> _answers = new Dictionary<StoryNpc, int>();
        readonly Dictionary<StoryNpc, int> _replies = new Dictionary<StoryNpc, int>();

        const string ProjectContext =
            "Graduation project discussion at SUTech, June 2030. Team 7, Zain (Cybersecurity) and Nour (Computer Science & AI), present " +
            "'Sanad': a smart and safe rescue network for Egyptian neighbourhoods - emergency alerts to trained neighbours nearby, a rescue " +
            "drone that finds people in alleys where cars can't go, and an assistant that understands Masri. It grew out of their first " +
            "Ramadan: delivering Iftar meals, helping the police catch a pickpocket at Al-Hussein without force, the hara and the lantern " +
            "workshop. Ask ONE short, real examiner question at a time about their project and react briefly to their answer. After their " +
            "second answer, thank them and say you have no more questions.";

        void Reset()
        {
            missionId = "graduation"; title = "The Graduation Project"; titleArabic = "مشروع التخرج";
            briefing = "Present your graduation project to the panel and answer their questions.";
            district = "SUTech"; reputationReward = 150;
        }

        [Tooltip("The teammate beside the presenters' spot when nobody plays them: Nour, or Zain when Nour leads.")]
        public StoryNpc nourStandIn;
        public StoryNpc zainStandIn;

        StoryNpc StandIn => StoryText.LeadIsNour && zainStandIn ? zainStandIn : nourStandIn;

        /// <summary>The teammate presents in person (a second player, or the stand-in), never "on the phone" at their own
        /// graduation.</summary>
        void SyncStandIn()
        {
            var s = StandIn;
            if (nourStandIn) SetActive(nourStandIn.gameObject, nourStandIn == s && !StoryHeroes.NourPlaying);
            if (zainStandIn) SetActive(zainStandIn.gameObject, zainStandIn == s && !StoryHeroes.NourPlaying);
        }

        /// <summary>One of Nour's lines: said by the player who has her, or by the stand-in beside Zain.</summary>
        IEnumerator Partner(string line, float seconds)
        {
            SyncStandIn();
            var s = StoryHeroes.NourPlaying ? null : StandIn;
            if (s != null && s.gameObject.activeInHierarchy) { s.Wave(); return Say("Nour", line, seconds); }
            return Say(Nour, line, seconds);
        }

        public override void ResetScene()
        {
            SyncStandIn();
            _answers.Clear(); _replies.Clear();
            // every examiner is ready with their first question, whoever the players walk up to first
            if (panel != null)
                for (int i = 0; i < panel.Length; i++)
                    if (panel[i] != null) { Prepare(panel[i], i); _answers[panel[i]] = 0; _replies[panel[i]] = 0; }
        }

        void OnSaid(ITalkable who, string msg) { if (who is StoryNpc n && _answers.ContainsKey(n)) _answers[n]++; }
        void OnReplied(ITalkable who, string msg) { if (who is StoryNpc n && _replies.ContainsKey(n)) _replies[n]++; }

        protected override IEnumerator Run()
        {
            DialogueUI.PlayerSaid += OnSaid;
            DialogueUI.NpcReplied += OnReplied;
            SyncStandIn();
            StoryEvents.Toast("June 2030 - four years after Orientation Day");
            SetStep("Present your graduation project, Sanad, to the discussion panel", presentSpot);
            if (presentSpot) yield return WaitHeroNear(presentSpot.position, 4f);

            var chair = panel != null && panel.Length > 0 ? panel[0] : null;
            yield return Say(chair, "Welcome, Team 7. Zain, Nour - the floor is yours. Then questions.", 4f);
            yield return Partner("Sanad is a rescue network for Egyptian neighbourhoods. When someone needs help, it alerts trained neighbours nearby, and our drone finds the person - even in alleys where cars can't go.", 6f);
            yield return Say("Zain", "And it's built to be safe: every alert is signed, every drone command is encrypted, and personal data follows Egypt's Data Protection Law.", 5.5f);
            yield return Partner("It started in our first Ramadan: a hara by Al-Ghouri, three Iftar meals against the clock, a pickpocket at Al-Hussein... we saw how much a neighbourhood can do together.", 6f);

            if (panel != null)
            {
                for (int i = 0; i < panel.Length; i++)
                {
                    var e = panel[i];
                    if (e == null) continue;
                    if (!_answers.ContainsKey(e)) { _answers[e] = 0; _replies[e] = 0; }
                    // if the panel is already open on the previous examiner, pass the word along the table
                    if (i > 0 && DialogueUI.IsOpen && StoryDialogue.CurrentHero != null)
                    {
                        yield return Wait(3.5f);
                        if (DialogueUI.IsOpen && StoryDialogue.CurrentHero != null) e.Interact(StoryDialogue.CurrentHero);
                    }
                    SetStep($"Answer {e.DisplayName}'s questions - type your answer, or pick one ({i + 1}/{panel.Length})", e.transform);
                    while (_replies[e] < answersPerExaminer || _answers[e] < answersPerExaminer)
                    {
                        // replies only count once the player has answered
                        if (_replies[e] > _answers[e]) _replies[e] = _answers[e];
                        yield return null;
                    }
                    StoryEvents.Toast($"{e.DisplayName}: no more questions.");
                }
            }

            // the verdict
            yield return Wait(3f);
            float t = 0f;
            while (DialogueUI.IsOpen && t < 5f) { t += Time.deltaTime; yield return null; }
            StoryDialogue.ForceClose();
            SetStep("The panel confers...", null);
            yield return Wait(2f);
            yield return Say(chair, "The panel has decided. Team 7, Sanad: Excellent, with honours - Imtiaz ma'a martabet el-sharaf.", 5f);
            yield return Say(chair, "Mabrouk, ya bash-mohandeseen! Four years ago I put you two in the same team. Best decision I ever made.", 5f);
            if (panel != null && panel.Length > 1 && panel[1]) yield return Say(panel[1], "For the record: nobody hacked your drone during the demo. I tried. Twice.", 4f);
            if (panel != null && panel.Length > 2 && panel[2]) yield return Say(panel[2], "Call me after graduation. Cairo needs this.", 3.5f);
            yield return Partner("Zain... we did it.", 2.5f);
            yield return Say("Zain", "From a ladder in a hara to this. Yalla, the families are waiting outside!", 4f);
        }

        void Prepare(StoryNpc e, int index)
        {
            e.SetContext(ProjectContext);
            if (e.npcId == "dr_mai")
            {
                e.openingLine = "Nour, your drone 'finds people'. How do you make sure the AI never accuses or follows an innocent person?";
                e.quickLines = new[] { "A human always decides - the AI only suggests", "It only looks for people who asked for help", "Masri voice data, collected with permission" };
                e.SetLines(
                    "Good: a human in the loop. Next: how does your assistant understand Masri, not only Modern Standard Arabic?",
                    "Mashallah. Clear and honest. That's all from me.");
                e.ClearReplies();
                e.AddReply("human|decide|person|people|police|loop|operator", "Good: a human always decides. Next: how does your assistant understand Masri, not only Modern Standard Arabic?");
                e.AddReply("masri|egyptian|dialect|voice|accent|data|permission", "Real Masri voices, collected with permission... Mashallah. That's all from me.");
            }
            else if (e.npcId == "dr_hesham")
            {
                e.ClearReplies();
                e.AddReply("sign|signed|signature|verify|verified|certificate|key", "Signed alerts, good. Next: what if someone jams or hijacks the drone's radio link?");
                e.AddReply("encrypt|encrypted|return|home|land|jam|hijack|link", "Encrypted link and a safe return-home. Tab... and people's locations: where are they stored, and when are they deleted?");
                e.AddReply("delete|deleted|store|location|privacy|law|151|data", "Kept only during the emergency, then deleted, and Law 151 respected. Thank you, that's all from me.");
            }
            else if (e.npcId == "eng_rania")
            {
                e.ClearReplies();
                e.AddReply("offline|sms|cheap|phone|internet|network|weak", "Offline with SMS, kowayes. And who will actually use it? A grandmother in Darb el-Ahmar won't read a manual.");
                e.AddReply("button|voice|grandmother|old|simple|easy|elderly", "Big buttons and voice in Masri - that's how you reach people. Last one: what does it cost, and who maintains it after you graduate?");
                e.AddReply("cost|cheap|volunteer|maintain|ngo|municipality|free|money", "Low cost and local volunteers. Realistic. Thank you, that was a good discussion.");
            }
        }

        protected override void OnStop()
        {
            DialogueUI.PlayerSaid -= OnSaid;
            DialogueUI.NpcReplied -= OnReplied;
        }

        public override IEnumerator Outro()
        {
            StoryEvents.Toast("Heroes of Egypt - Abtal Masr. Thank you for playing!");
            yield return Wait(3f);
        }
    }
}
