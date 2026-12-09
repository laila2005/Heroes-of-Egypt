using System.Collections;
using HeroesOfEgypt.Core;
using HeroesOfEgypt.Players;
using HeroesOfEgypt.Story;
using HeroesOfEgypt.World;
using UnityEngine;

namespace HeroesOfEgypt.Missions
{
    /// <summary>
    /// THE FAMILY IFTAR TABLE (سفرة الإفطار) - 2 Ramadan, Tuesday 9 February 2027, Zain's home on Talaat Harb Square.
    /// The heroes go up to the big old flat (high ceilings, a balcony over the square). Before the Adhan: give little Salma the
    /// fanous, send Tant Mona's plate back upstairs full (a plate never goes back empty), and put the dates and qamar el-din on
    /// the table. Then everyone sits and waits for the Maghrib Adhan and the Iftar cannon: dates and water first, Gedo's stories
    /// of the 70s and 80s, Amm Girgis (the Coptic neighbour) at the table as every year, and a video call from Alexandria.
    /// The flat is built away from the street and switched on only while the heroes are inside.
    /// </summary>
    public class FamilyIftarMission : StoryMission
    {
        [Header("Street")]
        public StoryInteractable buildingDoor;
        public StoryNpc bawab;

        [Header("The flat")]
        public GameObject interior;
        public Transform zainInside, nourInside;
        public StoryNpc mama, baba, salma, gedo, girgis, mona;
        public Seat gedoSofa;
        public Seat[] tableSeats;
        [Tooltip("Seats for Mama, Baba, Salma, Gedo, Girgis at the table (in that order).")]
        public Seat[] familySeats;
        public Transform salmaBalconySpot, balconySpot;

        [Header("Tasks")]
        public StoryInteractable plateCounter, flatDoor, landingDoor, datesTray, tableDrop;
        public Transform landingSpot, flatDoorInsideSpot;
        public GameObject plateOnCounter, trayOnCounter, trayOnTable, iftarFood, videoCall;
        public GameObject balconyLantern;
        public Light balconyLanternLight;

        [Header("Time")]
        [Tooltip("Game minutes per real second while preparing.")]
        public float prepClockSpeed = 0.12f;
        [Tooltip("On: the clock never waits - if the Maghrib Adhan comes before every job is done, the level starts again. " +
                 "Off: the clock holds a few minutes before Maghrib until the table is ready.")]
        public bool hardDeadline = true;

        [Header("Stars (instead of the times above)")]
        [Tooltip("Seconds from the start of the level until all three jobs are done: 2 stars at or under this...")]
        public float tableTwoStarSeconds = 240f;
        [Tooltip("...3 stars at or under this.")]
        public float tableThreeStarSeconds = 150f;

        StoryNpc[] Family => new[] { mama, baba, salma, gedo, girgis, mona };
        Vector3[] _home; float[] _homeYaw;
        bool _lantern, _plate, _table, _plateInHand, _trayInHand, _upstairs;
        HeroController _plateHero, _trayHero;
        bool _holdingClock;
        float _prepStart, _tableSeconds = -1f;

        const string AdhanFail = "The Adhan! The family sat down before the table was ready - try again!";

        /// <summary>Stars by how fast the table is ready: within 2.5 min = 3, within 4 min = 2, before the Adhan = 1.</summary>
        public override int EvaluateStars(float seconds)
        {
            if (_tableSeconds < 0f) return base.EvaluateStars(seconds);        // skipped (F9)
            return _tableSeconds <= tableThreeStarSeconds ? 3 : _tableSeconds <= tableTwoStarSeconds ? 2 : 1;
        }

        /// <summary>The Adhan before the jobs are done: with a hard deadline the level fails; otherwise the clock waits for
        /// the family a few minutes before Maghrib. Returns false when the level failed.</summary>
        bool BeforeAdhan(GameClock c)
        {
            if (c == null) return true;
            if (hardDeadline)
            {
                if (c.HoursUntilMaghrib > 0f) return true;
                Fail(AdhanFail);
                return false;
            }
            HoldClock(c.HoursUntilMaghrib < 4f / 60f);
            return true;
        }

        string MinutesLeft(GameClock c) =>
            hardDeadline && c != null ? $" - {Mathf.Max(0, Mathf.CeilToInt(c.HoursUntilMaghrib * 60f))} min" : "";

        protected override bool Urgent => true;

        void Reset()
        {
            missionId = "family_iftar"; title = "The Family Iftar Table"; titleArabic = "سفرة الإفطار";
            briefing = "Get home before the Adhan, help set the Iftar table, and break the fast with Zain's family.";
            district = "Downtown"; reputationReward = 80;
        }

        void Awake()
        {
            var fam = Family;
            _home = new Vector3[fam.Length]; _homeYaw = new float[fam.Length];
            for (int i = 0; i < fam.Length; i++)
                if (fam[i]) { _home[i] = fam[i].transform.position; _homeYaw[i] = fam[i].transform.eulerAngles.y; }
        }

        public override void ResetScene()
        {
            _lantern = _plate = _table = _plateInHand = _trayInHand = _upstairs = false;
            _tableSeconds = -1f;
            _plateHero = _trayHero = null;
            SetActive(interior, false);
            SetActive(plateOnCounter, true); SetActive(trayOnCounter, true);
            SetActive(trayOnTable, false); SetActive(iftarFood, false); SetActive(videoCall, false);
            SetActive(balconyLantern, false);
            if (balconyLanternLight) balconyLanternLight.enabled = false;
            foreach (var s in new[] { buildingDoor, plateCounter, flatDoor, landingDoor, datesTray, tableDrop })
                if (s) { s.ResetUses(); s.usable = false; }
            var fam = Family;
            for (int i = 0; i < fam.Length; i++)
                if (fam[i] && _home != null) { fam[i].OverrideInteract = null; fam[i].Warp(_home[i], _homeYaw[i]); }
            HoldClock(false);
        }

        public override void OnChapterExit()
        {
            foreach (var n in Family) if (n) n.StandUp();
            SetActive(interior, false);
        }

        protected override IEnumerator Run()
        {
            var c = GameClock.Instance;
            if (c != null) c.GameMinutesPerSecond = prepClockSpeed;
            _prepStart = Time.time; _tableSeconds = -1f;

            // 1) home
            if (buildingDoor) buildingDoor.usable = true;
            SetStep("Go home before the Adhan" + MinutesLeft(c) + ": Zain's building on Talaat Harb Square", buildingDoor ? buildingDoor.transform : null);
            if (bawab) bawab.SetContext("2 Ramadan, about half an hour before Maghrib. Zain and Nour are coming home for Iftar.");
            if (buildingDoor)
            {
                int used = buildingDoor.UseCount;
                while (buildingDoor.UseCount == used)
                {
                    if (!BeforeAdhan(c)) yield break;                            // a real deadline (or the Adhan waits)
                    SetStepText("Go home before the Adhan" + MinutesLeft(c) + ": Zain's building on Talaat Harb Square");
                    yield return null;
                }
                buildingDoor.usable = false;
            }
            yield return FadeAround(GoInside, 0.6f, 0.6f);
            StoryEvents.Toast("Zain's home - third floor, Talaat Harb Square");
            yield return Wait(0.8f);
            yield return Say(mama, "Zain! Finally! Wash your hands and help me - the table, the dates, and Tant Mona's plate. The Adhan is soon!", 5f);
            if (StoryHeroes.NourPlaying) yield return Say(mama, "And Nour, habibti! Ahlan, ahlan - you're one of the family. Come in!", 3.5f);

            // 2) before the Adhan: three jobs, in any order (in co-op, split them)
            if (salma)
            {
                salma.OverridePrompt = "Give Salma the fanous";
                salma.OverrideInteract = GiveLantern;
            }
            if (plateCounter) { plateCounter.usable = true; plateCounter.Used += FillPlate; }
            if (datesTray) { datesTray.usable = true; datesTray.Used += TakeTray; }
            if (tableDrop) tableDrop.Used += PutTray;
            if (flatDoor) flatDoor.Used += GoUpstairs;
            if (landingDoor) landingDoor.Used += ComeDown;
            if (mona) { mona.OverridePrompt = "Give Tant Mona her plate back (full!)"; mona.OverrideInteract = GivePlate; }

            while (!(_lantern && _plate && _table))
            {
                string todo = "";
                Transform target = null;
                void Add(string t, Transform tr) { todo += (todo.Length > 0 ? " / " : "") + t; if (target == null) target = tr; }
                if (_plateInHand) Add(_upstairs ? "give Tant Mona the plate" : "take the plate up to Tant Mona (the front door)", _upstairs ? (mona ? mona.transform : null) : (flatDoor ? flatDoor.transform : null));
                else if (_upstairs) Add("go back down to the flat (the stairs)", landingDoor ? landingDoor.transform : null);   // the other jobs are a floor below
                if (_trayInHand) Add("put the dates and qamar el-din on the table", tableDrop ? tableDrop.transform : null);
                if (!_lantern) Add("give Salma her fanous", salma ? salma.transform : null);
                if (!_plate && !_plateInHand) Add("fill Tant Mona's plate (kitchen)", plateCounter ? plateCounter.transform : null);
                if (!_table && !_trayInHand) Add("dates and qamar el-din to the table", datesTray ? datesTray.transform : null);
                SetStep("Before the Adhan" + MinutesLeft(c) + ": " + todo, target);
                if (!BeforeAdhan(c)) yield break;
                yield return null;
            }
            _tableSeconds = Time.time - _prepStart;
            HoldClock(true);                                 // the table is ready: the Adhan waits until everyone sits down
            Unhook();

            // 3) to the table
            yield return Say(mama, "Yalla, everyone to the table! Salma, come in from the balcony!", 3f);
            yield return FadeAround(SeatFamily, 0.5f, 0.5f);
            SetStep("Sit at the Iftar table (Interact on a chair)", FreeSeat());
            while (!AllHeroesSeated()) { SetStep("Sit at the Iftar table (Interact on a chair)", FreeSeat()); yield return null; }
            StoryHeroes.LockAll(true);                       // stay seated until the Adhan
            SetStep("Wait for the Maghrib Adhan", null);
            yield return Say(gedo, "Shhh... wait for the cannon. In my day we heard it from the Citadel all over Downtown.", 4f);
            yield return Say(salma, "Is it NOW? Is it now?", 2f);

            // 4) Maghrib: the cannon, the Adhan, dates and water
            HoldClock(false);
            if (c != null && c.HoursUntilMaghrib > 0f)
            {
                if (c.HoursUntilMaghrib > 1.5f / 60f) c.SkipTo(c.Today.Maghrib - 1.5f / 60f);
                c.GameMinutesPerSecond = 0.6f;
                float t = 0f;
                while (c.HoursUntilMaghrib > 0f && t < 10f) { t += Time.deltaTime; yield return null; }
                c.GameMinutesPerSecond = 0.25f;
            }
            if (Time.time - StoryCannonFx.LastFiredTime > 3f) StoryEvents.Subtitle("", "BOOM! The Iftar cannon fires from the Citadel. It's Maghrib!", 3.5f);
            yield return Wait(4.5f);
            yield return Say(baba, "Allahumma laka sumtu, wa 'ala rizqika aftartu. Bismillah, ya gama'a!", 4f);
            yield return Say(mama, "Dates and water first, then the lentil soup. Bel hana wel shefa!", 3.5f);
            yield return Say(girgis, "Kol sana wentom tayebeen! Om Zain, your molokheya reached the second floor - I couldn't wait downstairs.", 4.5f);
            yield return Say(girgis, "And this year our Great Lent starts right around your Eid. After you finish, it's my turn - ful and ta'ameya for fifty-five days!", 5f);
            yield return Say(baba, "Your aunt told me about Al-Hussein. You didn't touch him, you let the police do their job? That's my son.", 4.5f);
            yield return Say(gedo, "In 1978 we had ONE television for the whole building. Twenty people in this room for the Fawazeer!", 4.5f);
            yield return Say(baba, "Ya Baba, every Ramadan the same story!", 2.5f);
            yield return Say(gedo, "And every Ramadan you listen!", 2.5f);

            // 5) the video call from Alexandria
            SetActive(videoCall, true);
            if (StoryHeroes.NourPlaying)
            {
                yield return Say("Nour's mum (video call, Alexandria)", "Ramadan Kareem ya gama'a! Thank you for taking care of our Nour. She says your molokheya beats mine... traitor!", 5f);
                yield return Say("Teta (video call, Alexandria)", "Zain ya habibi, you look thin! In Eid you all come to Alexandria - I'm making kahk for an army.", 4.5f);
                yield return Say("Nour", "Teta, look - the whole square is lit up. And that's Salma's fanous on the balcony!", 4f);
            }
            else
            {
                yield return Say("Nour (video call, Alexandria)", "Ramadan Kareem from the Corniche! Listen... hear the waves? Teta made sobia.", 4.5f);
                yield return Say(salma, "NOUR! Look at my fanous! Zain MADE it!", 3f);
                yield return Say("Nour (video call, Alexandria)", "He made it?! With fire? I'm impressed, ya hacker. Save me some qatayef!", 4f);
            }
            SetActive(videoCall, false);

            // 6) after Iftar: talk with the family, then the balcony
            StoryHeroes.LockAll(false);
            if (gedo) gedo.SetContext("2 Ramadan 2027, just after Iftar at the family table. Zain and Nour delivered Iftar meals, helped catch a pickpocket at Al-Hussein (the police made the arrest), made a fanous with Amm Hassan, and this afternoon Zain drove three patients to Al-Hussein University Hospital on his volunteer ambulance shift.");
            SetStep("Iftar with the family: get up and talk to Gedo", gedo ? gedo.transform : null);
            if (gedo) yield return WaitTalk(gedo);
            SetStep("Step out onto the balcony over Talaat Harb Square", balconySpot);
            if (balconySpot) yield return WaitHeroNear(balconySpot.position, 1.8f);
            yield return Say("Zain", "Look at the square... the lights, the lanterns, the whole city breaking its fast together.", 4.5f);
            yield return Say(Nour, "Hagga Samira, Tant Mary, Hannah, Amm Hassan... one day, and we met half of Cairo.", 4.5f);
            yield return Say("Zain", "Ramadan Kareem, ya Nour.", 2.5f);
            yield return Say(Nour, "Allahu akram, ya Zain.", 2.5f);
        }

        // ---------------- the jobs ----------------

        void GoInside()
        {
            SetActive(interior, true);
            Physics.SyncTransforms();
            var fam = Family;
            for (int i = 0; i < fam.Length; i++)
                if (fam[i]) fam[i].Warp(_home[i], _homeYaw[i]);
            if (gedo && gedoSofa) gedo.SitOn(gedoSofa);
            foreach (var h in StoryHeroes.All())
                Place(h, StoryHeroes.IdOf(h) == Gameplay.HeroId.Nour ? (nourInside ? nourInside : zainInside) : zainInside);
        }

        bool GiveLantern(HeroController h)
        {
            if (_lantern) return false;
            _lantern = true;
            salma.OverrideInteract = null;
            StartCoroutine(LanternMoment());
            return true;
        }

        IEnumerator LanternMoment()
        {
            string what = StoryMemory.HasLantern
                ? $"a {StoryMemory.LanternShape} fanous with {LanternCraftUI.Describe(StoryMemory.LanternGlassIndices())} glass"
                : "a real tin fanous from Amm Hassan's";
            yield return Say(salma, "WAAAH! Is it really for me?! It's " + what + "!", 3.5f);
            yield return Say("Zain", "Made it myself, with Amm Hassan, under Bab Zuweila. Fire and everything.", 3.5f);
            yield return Say(salma, "I'm hanging it on the balcony so the WHOLE square can see it!", 3f);
            if (salmaBalconySpot) salma.WalkTo(salmaBalconySpot.position, 1.8f);
            float t = 0f;
            while (salmaBalconySpot && !salma.Arrived(0.5f) && t < 8f) { t += Time.deltaTime; yield return null; }
            SetActive(balconyLantern, true);
            var glass = StoryMemory.LanternGlassIndices();
            LanternWorkshopMission.TintLantern(balconyLantern, glass);
            if (balconyLanternLight) { balconyLanternLight.enabled = true; balconyLanternLight.color = LanternWorkshopMission.MixColour(glass); }
            StoryEvents.Toast("Salma's fanous now shines on the balcony");
            StoryEvents.Subtitle("Salma", "(Salma sings 'Wahawi ya Wahawi' and swings her fanous)", 3f);
        }

        void FillPlate(HeroController h)
        {
            if (_plate || _plateInHand) return;
            StoryChoiceUI.Show("Mama: \"A plate never goes back empty!\"", "Tant Mona sent mahshi this morning. What goes back on her plate?",
                new[] { "Basbousa (Mama's famous one)", "Qatayef with nuts", "Konafa" }, k =>
                {
                    string[] names = { "basbousa", "qatayef", "konafa" };
                    StoryMemory.PlateFilling = names[Mathf.Clamp(k, 0, 2)];
                    _plateInHand = true; _plateHero = h;
                    SetActive(plateOnCounter, false);
                    if (plateCounter) plateCounter.usable = false;
                    if (flatDoor) { flatDoor.usable = true; flatDoor.prompt = "Take the plate up to Tant Mona (4th floor)"; }
                    StoryEvents.Toast("Carrying: Tant Mona's plate, full of " + StoryMemory.PlateFilling);
                });
        }

        void GoUpstairs(HeroController h)
        {
            if (!_plateInHand || _upstairs) return;
            _upstairs = true;
            if (flatDoor) flatDoor.usable = false;
            StartCoroutine(FadeAround(() => { Place(h, landingSpot); }, 0.4f, 0.3f));
        }

        bool GivePlate(HeroController h)
        {
            if (!_plateInHand) return false;
            _plateInHand = false; _plate = true;
            mona.OverrideInteract = null;
            StartCoroutine(PlateMoment());
            if (landingDoor) { landingDoor.usable = true; landingDoor.prompt = "Go back down to the flat"; }
            return true;
        }

        IEnumerator PlateMoment()
        {
            yield return Say(mona, $"Ya habibi! And it came back full - {StoryMemory.PlateFilling}! Teslam edak, and tell your mother hers are the best in the building.", 4.5f);
            yield return Say(mona, "Go, go down, the Adhan is in a minute! Ramadan Kareem!", 3f);
        }

        void ComeDown(HeroController h)
        {
            if (landingDoor) landingDoor.usable = false;
            _upstairs = false;
            StartCoroutine(FadeAround(() => { Place(h, flatDoorInsideSpot ? flatDoorInsideSpot : zainInside); }, 0.4f, 0.3f));
        }

        void TakeTray(HeroController h)
        {
            if (_table || _trayInHand) return;
            _trayInHand = true; _trayHero = h;
            SetActive(trayOnCounter, false);
            if (datesTray) datesTray.usable = false;
            if (tableDrop) { tableDrop.usable = true; tableDrop.prompt = "Put the dates and qamar el-din on the table"; }
            StoryEvents.Toast("Carrying: dates and qamar el-din");
        }

        void PutTray(HeroController h)
        {
            if (!_trayInHand) return;
            _trayInHand = false; _table = true;
            SetActive(trayOnTable, true);
            if (tableDrop) tableDrop.usable = false;
            if (mama) mama.Say("Teslam edak! Dates first, like the Prophet did, peace be upon him.", 3f);
        }

        void SeatFamily()
        {
            SetActive(iftarFood, true);
            var fam = new[] { mama, baba, salma, gedo, girgis };
            for (int i = 0; i < fam.Length; i++)
                if (fam[i] && familySeats != null && i < familySeats.Length && familySeats[i]) fam[i].SitOn(familySeats[i]);
            // heroes stand next to a free chair
            int k = 0;
            foreach (var h in StoryHeroes.All())
            {
                var s = FreeSeat(k++);
                if (s != null) StoryHeroes.Place(h, s.position - s.forward * 0.8f, s.rotation);
            }
        }

        Transform FreeSeat(int skip = 0)
        {
            if (tableSeats == null) return null;
            foreach (var s in tableSeats)
                if (s && s.Free) { if (skip-- <= 0) return s.transform; }
            return null;
        }

        bool AllHeroesSeated()
        {
            var heroes = StoryHeroes.All();
            if (heroes.Count == 0) return false;
            foreach (var h in heroes) if (h.CurrentSeat == null) return false;
            return true;
        }

        void HoldClock(bool hold)
        {
            var c = GameClock.Instance;
            if (c == null || hold == _holdingClock) return;
            _holdingClock = hold;
            c.Paused = hold;
        }

        void Unhook()
        {
            if (plateCounter) plateCounter.Used -= FillPlate;
            if (datesTray) datesTray.Used -= TakeTray;
            if (tableDrop) tableDrop.Used -= PutTray;
            if (flatDoor) flatDoor.Used -= GoUpstairs;
            if (landingDoor) landingDoor.Used -= ComeDown;
            if (salma) salma.OverrideInteract = null;
            if (mona) mona.OverrideInteract = null;
        }

        protected override void OnStop()
        {
            Unhook();
            HoldClock(false);
        }

        public override IEnumerator Outro()
        {
            yield return Wait(1f);
            StoryEvents.Fade(1f, 1.5f);
            yield return Wait(1.6f);
            StoryEvents.Toast("The next night, 3 Ramadan...");
            yield return Wait(2f);
        }
    }
}
