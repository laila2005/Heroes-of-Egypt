using System.Collections;
using HeroesOfEgypt.Core;
using HeroesOfEgypt.Players;
using HeroesOfEgypt.Seasons;
using HeroesOfEgypt.Story;
using HeroesOfEgypt.World;
using UnityEngine;

namespace HeroesOfEgypt.Missions
{
    /// <summary>
    /// EID EVE (ليلة العيد) - the finale. The crescent of Shawwal was seen: tomorrow is Eid. Half past eleven at night, and
    /// the hara is baking kahk when Mido runs in: little Yassin slipped away in the Al-Hussein crowd while they were buying
    /// Eid balloons. Ask the people on the square (any order), follow the clues to the Musaharati, learn that Yassin hopped
    /// into a family's microbus to the Corniche, drive Abu Yassin's car across Cairo to the Nile, find him on the jet-car
    /// pontoon, and drive him home to his mother before the Eid takbeer. Closes on Eid morning in the hara: kahk, Eidiya
    /// and the whole cast, then the credits. Stars by time.
    /// </summary>
    public class EidEveMission : StoryMission
    {
        [Header("The hara")]
        public StoryNpc mido;
        public StoryNpc ummYassin;
        [Tooltip("Yassin at the hara: away for the whole search, back for the reunion.")]
        public StoryNpc haraYassin;
        public StoryNpc[] haraFriends;
        [Tooltip("Where the heroes stand for the reunion and Eid morning (the hara entrance).")]
        public Transform reunionSpot, reunionSpotNour;
        public Transform reunionYassinStart;

        [Header("Al-Hussein Square")]
        public Transform alHussein;
        [Tooltip("The people who saw Yassin (any order) and what each one says.")]
        public StoryNpc[] witnesses;
        [TextArea(2, 4)] public string[] clues;
        [Tooltip("Where each witness stands at the start (they may have walked off in another level).")]
        public Transform[] witnessHomes;
        public StoryNpc musaharati;
        public Transform[] musaharatiRoute;

        [Header("The drive")]
        public DrivableCar car;
        public Transform carSpot;
        [Tooltip("On the Corniche by the jet-car dock (the car is brought here if it was left far away).")]
        public Transform cornicheCarSpot;
        public Transform cornicheTarget;
        public StoryNpc lostYassin;
        public StoryNpc tantHoda;
        [Tooltip("The street by the hara where Yassin gets out.")]
        public Transform dropOff;
        public float dropRadius = 18f;

        string[] _witnessOpening;
        bool[] _asked;
        int _route;
        float _nextChant, _nextChatter;
        int _chatter;

        protected override bool Urgent => true;       // no street deeds pop up while a child is missing

        void Reset()
        {
            missionId = "eid_eve"; title = "Eid Eve"; titleArabic = "ليلة العيد";
            briefing = "Little Yassin got lost in the Eid Eve crowd: follow the clues across Cairo, find him and bring him home before Eid.";
            district = "Islamic Cairo / Corniche"; reputationReward = 250;
        }

        int Asked { get { int n = 0; if (_asked != null) foreach (var a in _asked) if (a) n++; return n; } }
        int WitnessCount => witnesses != null ? witnesses.Length : 0;
        static string Km(float m) => m >= 1000f ? $"{m / 1000f:0.0} km" : $"{Mathf.RoundToInt(m / 10f) * 10} m";
        bool InCar => car != null && car.Driver != null;

        public override void ResetScene()
        {
            _asked = new bool[WitnessCount];
            _route = 0; _chatter = 0;
            if (_witnessOpening == null)
            {
                _witnessOpening = new string[WitnessCount];
                for (int i = 0; i < WitnessCount; i++) if (witnesses[i]) _witnessOpening[i] = witnesses[i].openingLine;
            }
            for (int i = 0; i < WitnessCount; i++)
            {
                var w = witnesses[i];
                if (!w) continue;
                w.gameObject.SetActive(true);
                w.OverrideInteract = null;
                w.ClearReplies();
                if (witnessHomes != null && i < witnessHomes.Length && witnessHomes[i]) w.Warp(witnessHomes[i]);
                w.openingLine = StoryPersonas.Get(w.npcId)?.opening ?? _witnessOpening[i];
            }
            SetActive(haraYassin ? haraYassin.gameObject : null, false);         // he is the one who is lost
            SetActive(musaharati ? musaharati.gameObject : null, false);
            SetActive(lostYassin ? lostYassin.gameObject : null, false);
            SetActive(tantHoda ? tantHoda.gameObject : null, false);
            if (musaharati && musaharatiRoute != null && musaharatiRoute.Length > 0) musaharati.Warp(musaharatiRoute[0]);
            ParkVehicle(car, carSpot);
            if (mido) mido.openingLine = "Zain! Nour! Yassin is GONE! We were buying Eid balloons at Al-Hussein - I turned around for one second and he wasn't there!";
            if (ummYassin) ummYassin.openingLine = StoryPersonas.Get("umm_yassin")?.opening;
        }

        // ---------------- the search ----------------

        protected override IEnumerator Run()
        {
            if (mido == null || alHussein == null || car == null || lostYassin == null || dropOff == null)
            {
                SetStep("Eid Eve is not built in this scene"); yield return Wait(2f); yield break;
            }

            // 1) the hara: Yassin is missing
            SetStep("Mido is running to you - talk to him", mido.transform);
            mido.SetContext("Eid Eve, 29 Ramadan, 11:30 pm. Mido's little cousin Yassin (8) got lost in the crowd at Al-Hussein Square while " +
                            "they were buying Eid balloons. Mido is panicking and asks the heroes to help find him.");
            if (ummYassin) ummYassin.SetContext("Eid Eve. Her son Yassin (8) is lost somewhere around Al-Hussein. She is worried sick and gives " +
                                                "the heroes the keys to Abu Yassin's car, parked on Al-Azhar Street below Al-Hussein Square.");
            float t = 0f;
            int talked = mido.TalkCount;
            // the camera turns to Mido, and he really runs up the alley to the heroes (when the way is clear)
            foreach (var h in StoryHeroes.All())
            {
                var cam = h && h.cameraTransform ? h.cameraTransform.GetComponent<ThirdPersonCamera>() : null;
                var to = mido.transform.position - h.transform.position; to.y = 0f;
                if (cam && to.sqrMagnitude > 0.01f) cam.LookYaw(Quaternion.LookRotation(to).eulerAngles.y, 4f);
            }
            var meet = StoryHeroes.Nearest(mido.transform.position, out float meetDist);
            if (meet && meetDist > 4f)
            {
                var from = mido.transform.position + Vector3.up; var toHero = meet.transform.position + Vector3.up;
                bool clear = !Physics.Linecast(from, toHero, out var block, ~0, QueryTriggerInteraction.Ignore)
                             || block.collider.GetComponentInParent<HeroController>() != null;
                if (clear) mido.WalkTo(meet.transform.position + (mido.transform.position - meet.transform.position).normalized * 1.8f, 3.6f);
            }
            while (mido.TalkCount == talked && !StoryHeroes.AnyWithin(mido.transform.position, 3.5f) && t < 90f) { t += Time.deltaTime; yield return null; }
            mido.StopWalking();
            yield return WaitDialogueClosed(20f);
            yield return Say(mido, "We were at the balloon man at Al-Hussein. I turned around for ONE second and Yassin was gone. The whole of Cairo is out tonight!", 5f);
            yield return Say("Umm Yassin", "He's eight! He doesn't even have a phone... Ya Rabb, on Eid Eve of all nights.", 4.5f);
            yield return Say("Zain", "Don't worry, Umm Yassin. Somebody on that square saw him - we'll find him and bring him home.", 4.5f);
            yield return Say("Umm Yassin", "Take Abu Yassin's car - it's parked on Al-Azhar Street, right below Al-Hussein. Here are the keys. Bring my boy home before the Eid prayer, ya Zain...", 5f);
            yield return Say(Nour, StoryHeroes.NourPlaying ? "Mido, stay here in case he comes back. Yalla, Zain - to Al-Hussein!"
                                                          : "Mido, stay in the hara in case he comes back. I'll keep calling everyone we know - go, Zain!", 4.5f);
            StoryEvents.Toast("You have the keys to Abu Yassin's car");

            // 2) Al-Hussein: ask the people who were on the square
            SetStep("Go to Al-Hussein Square and ask who saw Yassin", alHussein);
            while (!StoryHeroes.AnyWithin(alHussein.position, 32f))
            {
                StoryHeroes.Nearest(alHussein.position, out float dd);
                SetStepText($"Go to Al-Hussein Square and ask who saw Yassin, {Km(dd)}");
                yield return null;
            }
            for (int i = 0; i < WitnessCount; i++)
            {
                var w = witnesses[i];
                if (!w) { _asked[i] = true; continue; }
                if (clues != null && i < clues.Length) w.openingLine = clues[i];
                w.SetContext("Eid Eve, 11:30 pm at Al-Hussein. The heroes are looking for Yassin, an 8-year-old boy in a blue shirt with a crescent-moon " +
                             "balloon who got lost in the crowd. What you saw: " + (clues != null && i < clues.Length ? clues[i] : ""));
                w.AddReply("where|went|go|direction|which way", "He followed the Musaharati's drum - the Musaharati does his round right around the square.");
                w.AddReply("musaharati|drum|mesaharaty", "Amm Bayoumi, the Musaharati, with his big drum. He's walking his round just off the square.");
            }
            SetStep($"Ask the people on the square about Yassin (0/{WitnessCount})", NearestUnasked());
            var counts = new int[WitnessCount];
            for (int i = 0; i < WitnessCount; i++) counts[i] = witnesses[i] ? witnesses[i].TalkCount : 0;
            while (Asked < WitnessCount)
            {
                for (int i = 0; i < WitnessCount; i++)
                {
                    if (_asked[i] || !witnesses[i] || witnesses[i].TalkCount == counts[i]) continue;
                    _asked[i] = true;
                    yield return WaitDialogueClosed(25f);
                    if (Asked < WitnessCount) StoryEvents.Toast($"Clue {Asked}/{WitnessCount}: Yassin followed the Musaharati's drum");
                    SetStep($"Ask the people on the square about Yassin ({Asked}/{WitnessCount})", NearestUnasked());
                }
                SetTarget(NearestUnasked());
                yield return null;
            }

            // 3) the Musaharati: follow the drum
            yield return Say(Nour, "Everyone says the same thing: he followed the Musaharati's drum. Listen - there it is!", 4f);
            if (musaharati)
            {
                SetActive(musaharati.gameObject, true);
                if (musaharatiRoute != null && musaharatiRoute.Length > 0) musaharati.Warp(musaharatiRoute[0]);
                musaharati.lookAtHeroes = false;
                musaharati.SetContext("Eid Eve. You are Amm Bayoumi, the Musaharati, drumming your round. Little Yassin walked with you to " +
                                      "Al-Azhar Street, then jumped into a family's microbus full of kids going to the Corniche by the Nile jet-car dock.");
                SetStep("Follow the drum - catch up with the Musaharati", musaharati.transform);
                while (!StoryHeroes.AnyWithin(musaharati.transform.position, 4.5f))
                {
                    Patrol();
                    StoryHeroes.Nearest(musaharati.transform.position, out float md);
                    if (md < 40f && Time.time > _nextChant)
                    {
                        _nextChant = Time.time + 7f;
                        StoryEvents.Subtitle("The Musaharati", (_route % 2 == 0) ? "Esha ya nayem... wahhed el-dayem! (dum, dum-dum)" : "Eid Mubarak, ya Gamaleya! (dum, dum-dum)", 3f);
                    }
                    SetStepText($"Follow the drum - catch up with the Musaharati, {Km(md)}");
                    yield return null;
                }
                musaharati.StopWalking();
                musaharati.lookAtHeroes = true;
                yield return Say("The Musaharati", "Yassin? The little one with the moon balloon - of course! He walked behind my drum all the way to Al-Azhar Street, singing louder than me.", 5.5f);
                yield return Say("The Musaharati", "Then a family's microbus stopped, full of kids in their Eid clothes going to the Corniche, and in he jumped with them! I shouted, but they were gone.", 6f);
            }
            yield return Say("Zain", "The Corniche - the jet cars! He hasn't stopped talking about them since we told him about suhoor on the Nile.", 4.5f);
            yield return Say(Nour, "Abu Yassin's car is just down on Al-Azhar Street, Zain. Yalla - to the Nile!", 3.5f);

            // 4) across Cairo to the Corniche
            SetActive(lostYassin.gameObject, true);
            SetActive(tantHoda ? tantHoda.gameObject : null, true);
            lostYassin.openingLine = "Zain! Nour! Did you see? The jet cars have LIGHTS on them!";
            var goal = cornicheTarget ? cornicheTarget : lostYassin.transform;
            SetStep("Get in Abu Yassin's car", car.transform);
            while (!InCar && !StoryHeroes.AnyWithin(goal.position, 300f))
            {
                Patrol();
                yield return null;
            }
            SetStep("Drive to the Corniche by the Nile Jet Cars dock", goal);
            while (!StoryHeroes.AnyWithin(goal.position, 30f))
            {
                StoryHeroes.Nearest(goal.position, out float d);
                SetStepText(InCar ? $"Drive to the Corniche by the Nile Jet Cars dock, {Km(d)}" : $"Get to the Corniche by the Nile Jet Cars dock, {Km(d)}");
                Chatter(false);
                yield return null;
            }

            // 5) Yassin on the pontoon
            SetStep("Find Yassin on the jet-car pontoon", lostYassin.transform);
            while (!StoryHeroes.AnyWithin(lostYassin.transform.position, 3.8f))
            {
                SetStepText(InCar ? "Park and walk down to the pontoon - Yassin is there!" : "Find Yassin on the jet-car pontoon");
                yield return null;
            }
            foreach (var h in StoryHeroes.All()) if (h && h.CurrentVehicle != null) h.ExitVehicle();
            yield return Say(lostYassin, "Zain! Nour! Look - the jet cars have LIGHTS! I just wanted to see them, like on the TV...", 4.5f);
            yield return Say(tantHoda != null ? tantHoda.DisplayName : "Tant Hoda", "Ya habibi, I'm so sorry - he climbed into our microbus with our kids at Al-Azhar Street. We only noticed at the Corniche! The jet-car man and I have been looking after him.", 6f);
            yield return Say(Nour, "Yassin, your mama is crying her eyes out. You can't just go off like that, ya habibi.", 4f);
            yield return Say(lostYassin, "...I'm sorry. I just wanted to see the Nile on the last night of Ramadan. Can we go home now? I miss Mama.", 5f);
            yield return Say("Zain", "Yalla, ya batal. Home - before the Eid prayer.", 3f);
            yield return FadeAround(() =>
            {
                SetActive(lostYassin.gameObject, false);
                SetActive(tantHoda ? tantHoda.gameObject : null, false);
                if (car && cornicheCarSpot && StoryHeroes.Flat(car.transform.position, cornicheCarSpot.position) > 150f) ParkVehicle(car, cornicheCarSpot);
            }, 0.5f, 0.4f);
            StoryEvents.Toast("Yassin is with you - he's holding Nour's hand all the way to the car");

            // 6) home to the hara
            _nextChatter = Time.time + 8f;
            SetStep("Drive Yassin home to the hara", car.transform);
            while (true)
            {
                StoryHeroes.Nearest(dropOff.position, out float d);
                bool there = d <= dropRadius && (!InCar || Mathf.Abs(car.Speed) < 4f);
                if (there) break;
                if (!InCar && d > 120f) { SetTarget(car.transform); SetStepText("Back to Abu Yassin's car - Yassin is waiting in the back seat"); }
                else { SetTarget(dropOff); SetStepText($"Drive Yassin home to the hara, {Km(d)} - Umm Yassin is waiting"); }
                Chatter(true);
                yield return null;
            }
            SetStep("Yassin is home", null);
        }

        Transform NearestUnasked()
        {
            Transform best = null; float bd = float.MaxValue;
            for (int i = 0; i < WitnessCount; i++)
            {
                if (_asked[i] || !witnesses[i]) continue;
                StoryHeroes.Nearest(witnesses[i].transform.position, out float d);
                if (d < bd) { bd = d; best = witnesses[i].transform; }
            }
            return best;
        }

        /// <summary>The Musaharati walks his round around the square, drumming.</summary>
        void Patrol()
        {
            if (musaharati == null || !musaharati.gameObject.activeInHierarchy || musaharatiRoute == null || musaharatiRoute.Length < 2) return;
            var target = musaharatiRoute[_route % musaharatiRoute.Length];
            if (!target) return;
            if (StoryHeroes.Flat(musaharati.transform.position, target.position) < 0.8f || musaharati.Arrived(0.8f))
            {
                _route++;
                musaharati.WalkTo(musaharatiRoute[_route % musaharatiRoute.Length].position, 1.15f);
            }
        }

        static readonly string[] YassinChatter =
        {
            "Can we put on Mahragan FM? Press R! Pleeease!",
            "Is Mama very angry? ...Very very?",
            "Look at all the lights! Is the whole of Cairo awake tonight?",
            "When I'm big I'm going to drive a jet car AND an ambulance AND a helicopter.",
            "Tomorrow is Eid! New clothes, Eidiya, kahk... and a new balloon. Mine flew away.",
            "Zain, you drive better than Abu Yassin. Don't tell him.",
        };

        void Chatter(bool yassinAboard)
        {
            if (!InCar || Time.time < _nextChatter) return;
            _nextChatter = Time.time + 24f;
            if (!yassinAboard)
            {
                if (_chatter++ % 2 == 0) StoryEvents.Subtitle(Nour, StoryHeroes.NourPlaying ? "Al-Azhar Street, over the bridge, then straight to Tahrir and the Nile. Hurry, Zain!" : "Captain Tarek radioed the Corniche posts. Keep going, Zain - straight to the Nile!", 4f);
                return;
            }
            StoryEvents.Subtitle("Yassin (in the back seat)", YassinChatter[_chatter++ % YassinChatter.Length], 3.8f);
        }

        protected override void OnStop()
        {
            if (musaharati) musaharati.StopWalking();
        }

        public override void OnChapterExit()
        {
            for (int i = 0; i < WitnessCount; i++)
            {
                var w = witnesses[i];
                if (!w) continue;
                w.ClearReplies();
                w.openingLine = StoryPersonas.Get(w.npcId)?.opening ?? (_witnessOpening != null && i < _witnessOpening.Length ? _witnessOpening[i] : w.openingLine);
            }
            if (haraYassin) { SetActive(haraYassin.gameObject, true); haraYassin.openingLine = StoryPersonas.Get(haraYassin.npcId)?.opening; }
            if (mido) mido.openingLine = StoryPersonas.Get(mido.npcId)?.opening;
            SetActive(musaharati ? musaharati.gameObject : null, false);
            SetActive(lostYassin ? lostYassin.gameObject : null, false);
            SetActive(tantHoda ? tantHoda.gameObject : null, false);
        }

        // ---------------- the reunion, then Eid morning ----------------

        void FaceHeroes(Transform spot, float pitch)
        {
            if (spot == null) return;
            foreach (var h in StoryHeroes.All())
            {
                var cam = h && h.cameraTransform ? h.cameraTransform.GetComponent<ThirdPersonCamera>() : null;
                if (cam) cam.LookYaw(spot.eulerAngles.y, pitch);
            }
        }

        public override IEnumerator Outro()
        {
            // the reunion at the hara entrance
            yield return FadeAround(() =>
            {
                foreach (var h in StoryHeroes.All()) if (h && h.CurrentVehicle != null) h.ExitVehicle();
                if (reunionSpot) StoryHeroes.PlaceBoth(reunionSpot, reunionSpotNour ? reunionSpotNour : reunionSpot);
                FaceHeroes(reunionSpot, -4f);
                if (haraYassin)
                {
                    SetActive(haraYassin.gameObject, true);
                    if (reunionYassinStart) haraYassin.Warp(reunionYassinStart);
                    haraYassin.openingLine = "I saw the jet cars, Mama! ...And I'm never, ever going off alone again. Promise.";
                }
                if (ummYassin) ummYassin.openingLine = "Allah yekhallikom ya wlad. You brought my heart back to me.";
            }, 0.6f, 0.5f);
            if (haraYassin && ummYassin) haraYassin.WalkTo(ummYassin.transform.position + (haraYassin.transform.position - ummYassin.transform.position).normalized * 0.7f, 3.2f);
            yield return Say(ummYassin, "YASSIN! Ya habibi, ya rouhi! Where were you?!", 3.5f);
            yield return Say("Yassin", "I saw the jet cars, Mama! ...I'm sorry. I'm never going off alone again. Promise.", 4.5f);
            yield return Say(ummYassin, "Zain, Nour - Allah yekhallikom. You brought my heart back to me tonight.", 4.5f);
            yield return Say(mido, "Hey Yassin... I bought you a new balloon. A moon one. Don't let go of this one, ok?", 4f);
            yield return Say("The mosques of Al-Azhar", "Allahu akbar, Allahu akbar, Allahu akbar, la ilaha illa Allah... (the Eid takbeer fills the hara)", 5f);

            // Eid morning
            yield return FadeAround(() =>
            {
                var clock = GameClock.Instance;
                if (clock != null)
                {
                    clock.SetDateTime(StoryProgress.RamadanDate(29).Date.AddDays(1).AddHours(8.5));
                    clock.GameMinutesPerSecond = 0.05f;
                }
                if (SeasonManager.Instance != null) SeasonManager.Instance.SetMode(SeasonManager.Mode.ForceEidAlFitr);
                if (reunionSpot) StoryHeroes.PlaceBoth(reunionSpot, reunionSpotNour ? reunionSpotNour : reunionSpot);
                FaceHeroes(reunionSpot, -2f);
                if (haraYassin && reunionYassinStart) haraYassin.Warp(reunionYassinStart.position + reunionYassinStart.forward * 2.2f, reunionYassinStart.eulerAngles.y + 180f);
            }, 1.0f, 1.2f);
            StoryEvents.Toast("Eid al-Fitr morning - 1 Shawwal 1448");
            yield return Wait(1.5f);
            yield return Say(mido, "Kol sana wentom tayebin! Zain... Nour... it's Eidiya time, right? RIGHT?", 4f);
            if (haraFriends != null && haraFriends.Length > 0 && haraFriends[0])
                yield return Say(haraFriends[0], "I hung Eid balloons on the garland - gold and red, like our Ramadan decorations. The hara is still the most beautiful in Cairo!", 5f);
            yield return Say(ummYassin, "Kahk, fresh from the oven - take, take! Nobody leaves my house hungry on Eid.", 4f);
            yield return Say("Yassin", "Next Ramadan I'm going to hold the box AND climb the ladder. And ride a jet car. With Mama.", 4.5f);
            yield return Say(Nour, StoryHeroes.NourPlaying ? "From Orientation Day to Eid morning... what a year, Zain." : "From Orientation Day to Eid morning... what a year, Zain. Kol sana wenta tayeb!", 4.5f);
            yield return Say("Zain", "Same team next year?", 2.5f);
            yield return Say(Nour, "Team 7. Always.", 3f);
            StoryEvents.Toast("Eid Mubarak - kol sana wentom tayebin! Thank you for playing Heroes of Egypt.");
            yield return Wait(4f);
        }
    }
}
