using System.Collections;
using HeroesOfEgypt.Players;
using HeroesOfEgypt.Story;
using UnityEngine;

namespace HeroesOfEgypt.Missions
{
    /// <summary>
    /// PICKPOCKET IN THE CROWD (حرامي في الزحمة) - night of 1 Ramadan, Al-Hussein Square, after Iftar and Taraweeh.
    /// A young man in a green tracksuit snatches a tourist's wallet and runs into Khan el-Khalili. The heroes ask Amm Reda, the
    /// 'erq sous seller, who saw everything, then find the thief and stay right behind him until he gives up. No fighting, no
    /// weapons: Captain Tarek of the Tourism & Antiquities Police walks over and makes the arrest, and the heroes return the
    /// wallet to Hannah. Players may also chase him straight away; the steps adapt.
    /// </summary>
    public class PickpocketMission : StoryMission
    {
        public StoryNpc tourist, witness, officer;
        public StoryThief thief;
        [Tooltip("Where the thief hides (toward Sikket el-Badestan, Khan el-Khalili).")]
        public Transform hideout;
        [Tooltip("The Tourist Police post on the square (the officer starts and ends here).")]
        public Transform policePost;
        public float snatchAfterSeconds = 6f;

        [Header("The chase")]
        [Tooltip("He slips away if no hero is within this distance of him (metres)...")]
        public float loseDistance = 45f;
        [Tooltip("...for this many seconds in a row during the chase: the level starts again.")]
        public float loseSeconds = 30f;

        [Header("Stars (instead of the times above)")]
        [Tooltip("Seconds from the moment he runs from the heroes until he gives up: 2 stars at or under this...")]
        public float chaseTwoStarSeconds = 60f;
        [Tooltip("...3 stars at or under this.")]
        public float chaseThreeStarSeconds = 40f;

        /// <summary>The heroes are carrying Hannah's wallet back to her.</summary>
        public bool HasWallet { get; private set; }

        float _chaseStart = -1f, _chaseSeconds = -1f;

        /// <summary>Stars by the chase: caught within 40 s of him running = 3, within 60 s = 2, otherwise 1.</summary>
        public override int EvaluateStars(float seconds)
        {
            if (_chaseSeconds < 0f) return base.EvaluateStars(seconds);       // no chase measured (no thief, or skipped)
            return _chaseSeconds <= chaseThreeStarSeconds ? 3 : _chaseSeconds <= chaseTwoStarSeconds ? 2 : 1;
        }

        protected override bool Urgent => true;

        void Reset()
        {
            missionId = "pickpocket"; title = "Pickpocket in the Crowd"; titleArabic = "حرامي في الزحمة";
            briefing = "A tourist's wallet was snatched. Find a witness, keep the thief in sight until he gives up, and let the police make the arrest.";
            district = "Islamic Cairo"; reputationReward = 100;
        }

        public override void ResetScene()
        {
            HasWallet = false;
            _chaseStart = -1f; _chaseSeconds = -1f;
            if (thief) thief.ResetThief();
            if (officer && policePost) officer.Warp(policePost);
            if (officer) officer.gameObject.SetActive(true);
            if (tourist) { tourist.OverrideInteract = null; tourist.ClearReplies(); tourist.openingLine = StoryPersonas.Get(tourist.npcId)?.opening; }
            if (witness) { witness.ClearReplies(); witness.openingLine = StoryPersonas.Get(witness.npcId)?.opening; }
        }

        protected override IEnumerator Run()
        {
            if (tourist) tourist.SetContext("Night of 1 Ramadan at Al-Hussein. Her wallet has just been snatched by a young man in a green tracksuit.");
            if (witness) witness.SetContext("He saw the thief: green tracksuit, about twenty, ran west into Khan el-Khalili toward Sikket el-Badestan.");

            // 1) a Ramadan night on the square... and the snatch
            SetStep("Enjoy the Ramadan night at Al-Hussein Square", tourist ? tourist.transform : null);
            float t = 0f;
            while (t < snatchAfterSeconds && !(tourist && StoryHeroes.AnyWithin(tourist.transform.position, 9f))) { t += Time.deltaTime; yield return null; }
            if (thief && hideout) thief.RunTo(hideout.position);
            if (tourist) tourist.openingLine = "He just grabbed it from my bag and ran! My wallet, my cards... Please, did anyone see where he went?";
            if (witness) witness.openingLine = "Shoft kol haga ya basha - I saw everything! A skinny young guy, about twenty, in a GREEN tracksuit, training akhdar. " +
                                               "He ran into Khan el-Khalili, toward Sikket el-Badestan. Don't fight him, just don't lose him - the Tourist Police are right here.";
            yield return Say(tourist, "Hey! HEY! My wallet! He took my wallet!", 3f);
            yield return Say("Zain", "There - the guy running toward the market! Nour, did you see his face?", 3.5f);

            bool Chasing()
            {
                bool on = thief != null && (thief.Current == StoryThief.State.Fleeing || thief.Current == StoryThief.State.Cornered);
                if (on && _chaseStart < 0f) _chaseStart = Time.time;          // the chase clock (stars) starts when he runs
                return on;
            }

            // 2) the tourist, then the witness (unless the heroes are already on his heels)
            if (!Chasing())
            {
                SetStep("Talk to the tourist - she's been robbed", tourist ? tourist.transform : null);
                yield return WaitTalkOr(tourist, Chasing);
            }
            if (!Chasing())
            {
                SetStep("Ask around: Amm Reda the 'erq sous seller saw everything", witness ? witness.transform : null);
                yield return WaitTalkOr(witness, Chasing);
            }
            if (!Chasing())
            {
                SetStep("Find the man in the green tracksuit - Khan el-Khalili, toward Sikket el-Badestan", hideout);
                while (!Chasing()) yield return null;
            }

            // 3) the chase: stay right behind him until he gives up. Lose him (nobody within 45 m) for 30 s and he slips away.
            if (thief != null && thief.Current != StoryThief.State.Cornered)
            {
                Chasing();
                StoryEvents.Toast("Don't touch him - just stay right behind him until he gives up!");
                float lost = 0f;
                while (thief.Current != StoryThief.State.Cornered)
                {
                    StoryHeroes.Nearest(thief.transform.position, out float dist);
                    lost = dist > loseDistance ? lost + Time.deltaTime : 0f;
                    if (lost >= loseSeconds)
                    {
                        Fail("He slipped away into the crowd - try again!");
                        yield break;
                    }
                    int pct = Mathf.RoundToInt(thief.CornerProgress * 100f);
                    if (lost > 2f)
                        SetStep($"You're losing him! Catch up - {Mathf.CeilToInt(loseSeconds - lost)} s before he slips away", thief.transform);
                    else
                        SetStep(pct > 0 ? $"Stay right behind him! He's giving up... {pct}%" : "Chase him! Stay right behind him until he gives up", thief.transform);
                    yield return null;
                }
            }
            if (_chaseStart >= 0f) _chaseSeconds = Time.time - _chaseStart;
            yield return Say("Pickpocket", "Khalas, khalas! I give up... I'm sorry. I'm sorry.", 3f);
            yield return Say("Zain", "Calm down, nobody's going to hurt you. Stay right there - the police are coming.", 3.5f);

            // 4) the Tourist Police make the arrest
            if (officer != null && thief != null)
            {
                SetStep("Wait for the Tourist Police", officer.transform);
                if (StoryHeroes.Flat(officer.transform.position, thief.transform.position) > 45f)
                {
                    // he hurries over from the post; out of sight he is already close - on the same street as the heroes,
                    // 14 m back along his walking route (a point merely snapped to the NavMesh can be inside a building)
                    var p = ApproachPoint(policePost ? policePost.position : officer.transform.position, thief.transform.position, 14f);
                    officer.Warp(p, Quaternion.LookRotation(Flat(thief.transform.position - p) + Vector3.forward * 0.001f).eulerAngles.y);
                }
                officer.WalkTo(thief.transform.position, 2.6f);
                float w = 0f;
                while (StoryHeroes.Flat(officer.transform.position, thief.transform.position) > 2f && w < 20f) { w += Time.deltaTime; yield return null; }
                officer.StopWalking();
                yield return Say(officer, "Tourism and Antiquities Police. Good evening, shabab.", 3f);
                yield return Say(officer, "You did exactly the right thing: no force, you just didn't let him out of your sight. We'll take it from here.", 5f);
                thief.FollowEscort(officer.transform);
                yield return Say(officer, "Here is the lady's wallet. Give it back to her - she can sign the report at our office tomorrow.", 4.5f);
                HasWallet = true;
                StoryEvents.Toast("Got it: Hannah's wallet");
                if (policePost) officer.WalkTo(policePost.position, 1.5f);
                StartCoroutine(LeaveLater());
            }
            else HasWallet = true;

            // 5) return the wallet
            if (tourist != null)
            {
                SetStep("Give the wallet back to Hannah", tourist.transform);
                bool given = false;
                tourist.OverridePrompt = "Give Hannah her wallet";
                tourist.OverrideInteract = h => { given = true; HasWallet = false; tourist.OverrideInteract = null; return true; };
                while (!given) yield return null;
                yield return Say(tourist, "My wallet! Everything is still inside... I don't know what to say. Shokran, shokran!", 4f);
                yield return Say(Nour, "Ramadan Kareem, Hannah. Welcome to Cairo - the real one.", 3.5f);
            }
        }

        IEnumerator WaitTalkOr(StoryNpc npc, System.Func<bool> or)
        {
            if (npc == null) yield break;
            int before = npc.TalkCount;
            while (npc.TalkCount == before && !or()) yield return null;
            while (HeroesOfEgypt.AI.DialogueUI.IsOpen && !or()) yield return null;
        }

        static Vector3 Flat(Vector3 v) { v.y = 0f; return v; }

        /// <summary>A walkable spot 'back' metres before 'to' on the walking route from 'from' (so it is connected to where
        /// the heroes stand); without a route, the nearest connected spot around 'to'.</summary>
        static Vector3 ApproachPoint(Vector3 from, Vector3 to, float back)
        {
            var path = new UnityEngine.AI.NavMeshPath();
            // people walk on the humanoid NavMesh (agent type 0), not the car one
            var all = new UnityEngine.AI.NavMeshQueryFilter { agentTypeID = 0, areaMask = UnityEngine.AI.NavMesh.AllAreas };
            if (!UnityEngine.AI.NavMesh.SamplePosition(to, out var th, 4f, all)) return to;
            if (UnityEngine.AI.NavMesh.SamplePosition(from, out var fr, 8f, all)
                && UnityEngine.AI.NavMesh.CalculatePath(fr.position, th.position, all, path)
                && path.status == UnityEngine.AI.NavMeshPathStatus.PathComplete && path.corners.Length >= 2)
            {
                var c = path.corners;
                float left = back;
                for (int k = c.Length - 1; k > 0; k--)
                {
                    float seg = Vector3.Distance(c[k], c[k - 1]);
                    if (seg >= left) return Vector3.Lerp(c[k], c[k - 1], left / Mathf.Max(seg, 0.001f));
                    left -= seg;
                }
                return c[0];
            }
            // no route from the post: try spots around him, keep the first one he can walk to the thief from
            for (int a = 0; a < 12; a++)
            {
                var dir = Quaternion.Euler(0f, a * 30f, 0f) * Vector3.forward;
                if (!UnityEngine.AI.NavMesh.SamplePosition(th.position + dir * back, out var h, 3f, all)) continue;
                if (UnityEngine.AI.NavMesh.CalculatePath(h.position, th.position, all, path)
                    && path.status == UnityEngine.AI.NavMeshPathStatus.PathComplete) return h.position;
            }
            return th.position;
        }

        IEnumerator LeaveLater()
        {
            yield return Wait(12f);
            if (thief) thief.gameObject.SetActive(false);
            if (officer && policePost) officer.Warp(policePost);
        }

        protected override void OnStop()
        {
            if (tourist) tourist.OverrideInteract = null;
        }

        public override IEnumerator Outro()
        {
            yield return Say(tourist, "All these lanterns... is it true they are still made by hand? I would love to see that.", 4f);
            yield return Say("Zain", "Even better - Amm Hassan's workshop, by Bab Zuweila. He's been making fawanees for fifty years.", 4f);
            yield return Say(Nour, "And Salma's fanous! You promised your sister. Yalla, down El-Moez Street!", 3.5f);
            if (tourist) tourist.openingLine = "Thank you again! I'll never forget my Ramadan night in Cairo.";
            if (witness) witness.openingLine = "Mashallah 'alekom! No fighting, and the police took him. Here - 'erq sous, on the house!";
        }
    }
}
