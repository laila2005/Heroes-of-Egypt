using System.Collections;
using HeroesOfEgypt.Core;
using HeroesOfEgypt.Players;
using HeroesOfEgypt.Story;
using UnityEngine;

namespace HeroesOfEgypt.Missions
{
    /// <summary>
    /// IFTAR RUSH (سباق الإفطار) - 1 Ramadan, Monday 8 February 2027, Al-Azhar Street.
    /// Hagga Samira cooks Iftar for neighbours who can't cook today; the heroes pick the hot meals up from her kitchen and
    /// deliver them to every family before the Maghrib Adhan. The deadline is the REAL Maghrib time of the game day. Faster =
    /// hotter food = bonus reputation. The two heroes can split up to cover the street. At Maghrib the Iftar cannon fires and
    /// Tant Mary insists they break their fast with a date and water at her door, as Egyptians do with anyone still in the street.
    /// </summary>
    public class IftarRushMission : StoryMission
    {
        public DeliveryPoint[] deliveries;
        [Tooltip("If the game clock is earlier than this many hours before Maghrib when the run starts, jump the clock forward.")]
        public float startHoursBeforeMaghrib = 0.75f;
        [Tooltip("Food stays fully hot for this many game minutes, then cools down.")]
        public float hotMinutes = 20f;
        public int bonusPerHotMeal = 10;
        [Tooltip("Game minutes per real second during the run (tuned so running makes it, the car makes it hot).")]
        public float clockSpeedDuringRun = 0.14f;

        [Header("Zain's car")]
        [Tooltip("The family car parked by the kitchen: the meals go on the back seat and the heroes drive the round " +
                 "(on foot it is a long jog - the clock is tuned so only the car gets every meal there hot).")]
        public World.DrivableCar car;
        [Tooltip("Where the car is parked at the start (and back there on a retry).")]
        public Transform carSpot;

        [Header("Story (optional)")]
        [Tooltip("Hagga Samira: talk to her to pick up the meals. Empty = the run starts at once (debug F5).")]
        public StoryNpc giver;
        [Tooltip("Tant Mary at the last family's door: dates and water at Maghrib.")]
        public StoryNpc thanker;

        [Header("Stars (instead of the times above)")]
        [Tooltip("2 stars: every meal delivered with at least this many game minutes to spare before Maghrib. " +
                 "3 stars: every meal delivered hot (within hotMinutes of the start).")]
        public float twoStarSpareMinutes = 10f;

        int _delivered, _hot, _hotMeals;
        float _spareMinutes = -1f;
        float _startHour;
        float _clockSpeedBefore = -1f;
        bool _wantCar;

        protected override bool Urgent => true;

        void Reset()
        {
            missionId = "iftar_rush";
            title = "Iftar Rush";
            titleArabic = "سباق الإفطار";
            briefing = "Deliver hot Iftar meals to every family before the Maghrib Adhan.";
            briefingArabic = "وصّل وجبات الإفطار السخنة لكل العيلات قبل أذان المغرب.";
            district = "Islamic Cairo";
            reputationReward = 80;
        }

        /// <summary>The next family on the route along Al-Azhar Street (HUD waypoint).</summary>
        public override Transform ObjectiveTarget
        {
            get
            {
                if (State != MissionState.Active) return null;
                if (_wantCar && car != null) return car.transform;
                if (deliveries != null)
                    foreach (var d in deliveries)
                        if (d != null && d.Active && !d.Delivered) return d.transform;
                return base.ObjectiveTarget;
            }
        }

        public override void ResetScene()
        {
            _delivered = 0; _hot = 0; _hotMeals = 0; _spareMinutes = -1f; _wantCar = false;
            if (deliveries != null) foreach (var d in deliveries) if (d) d.Deactivate();
            ParkVehicle(car, carSpot);
        }

        /// <summary>Every meal hot = 3 stars; every meal with 10 minutes to spare before Maghrib = 2; in time = 1.</summary>
        public override int EvaluateStars(float seconds)
        {
            int total = deliveries != null ? deliveries.Length : 0;
            if (_spareMinutes < 0f || total == 0) return base.EvaluateStars(seconds);      // no clock (or skipped)
            if (_hotMeals >= total) return 3;
            return _spareMinutes >= twoStarSpareMinutes ? 2 : 1;
        }

        protected override IEnumerator Run()
        {
            int total = deliveries != null ? deliveries.Length : 0;
            // 1) pick up the meals
            if (giver != null)
            {
                SetStep("Pick up the hot meals from Hagga Samira's kitchen on Al-Azhar Street", giver.transform);
                giver.SetContext("1 Ramadan, about an hour before Maghrib. She gives the heroes three hot Iftar meals to deliver along Al-Azhar Street.");
                yield return WaitTalk(giver);
                yield return Say(giver, car != null
                    ? "The meals are on the back seat of your car, ya habibi. El-Masry, Abdel-Fattah, then the Girgis family - drive, before the Adhan!"
                    : "Yalla ya habibi, run! El-Masry, Abdel-Fattah, then the Girgis family. Before the Adhan!", 4.5f);
            }

            // 2) the run against the real Maghrib time
            var c = GameClock.Instance;
            if (c != null)
            {
                // always the same run, however long the chat with Hagga Samira took (the clock was tuned for this much time)
                c.SetHour(c.Today.Maghrib - startHoursBeforeMaghrib);
                _clockSpeedBefore = c.GameMinutesPerSecond;
                c.GameMinutesPerSecond = clockSpeedDuringRun;
            }
            _startHour = c ? c.Hour : 0f;
            _delivered = 0; _hot = 0; _hotMeals = 0; _spareMinutes = -1f;
            if (deliveries != null) foreach (var d in deliveries) if (d) d.Activate(OnDelivered);
            if (car != null)
            {
                // the clock is already running: get in the car (the doors are down alleys - park, hop out, run the meal in)
                _wantCar = true;
                StoryEvents.Toast("Drive close, then get out (E) and run the meal to the door.");
            }
            else if (total > 1 && StoryHeroes.Count > 1) StoryEvents.Toast("Tip: split up! Each hero can carry meals to a different family.");

            while (_delivered < total)
            {
                // the car marker stays up until someone drives it (or goes on foot anyway and delivers a meal)
                if (_wantCar && (car == null || car.Driver != null || _delivered > 0)) _wantCar = false;
                if (c != null && c.HoursUntilMaghrib <= 0f)
                {
                    RestoreClock();
                    Fail("The Adhan sounded before every meal arrived. The families waited - try again!");
                    yield break;
                }
                string time = c ? $" - {Mathf.Max(0, Mathf.CeilToInt(c.HoursUntilMaghrib * 60f))} min to Maghrib" : "";
                string hot = _hotMeals > 0 ? $", {_hotMeals} hot" : "";
                // how long the food stays hot (3 stars): the reason to take the car
                float hotLeft = c ? hotMinutes - (c.Hour - _startHour) * 60f : 0f;
                if (hotLeft > 0f && !_wantCar) hot += $" - food hot for {Mathf.CeilToInt(hotLeft)} more min";
                SetStepText(_wantCar ? $"Get in your car - the meals are on the back seat{time}" : $"Meals delivered {_delivered}/{total}{hot}{time}");
                yield return null;
            }
            if (c != null) _spareMinutes = Mathf.Max(0f, c.HoursUntilMaghrib * 60f);
            RestoreClock();
            StoryMemory.HotMeals = _hotMeals;
            AddBonus(_hot);
        }

        void OnDelivered(DeliveryPoint point, HeroController hero)
        {
            _delivered++;
            var c = GameClock.Instance;
            bool hot = c && (c.Hour - _startHour) * 60f <= hotMinutes;
            if (hot) { _hot += bonusPerHotMeal; _hotMeals++; }
            string fam = point ? point.familyName : "The family";
            string line = fam.Contains("Masry") ? "Teslam edak ya ibni! My grandson was going to cook... Allah yekhallik!"
                        : fam.Contains("Abdel") ? "Shhh, the baby is sleeping... shokran ya habibi! Ramadan Kareem!"
                        : fam.Contains("Girgis") ? "From Hagga Samira? She never forgets us! Rafik will be so happy."
                        : "Teslam edak! Ramadan Kareem!";
            StoryEvents.Subtitle(fam, line, 3.5f);
            StoryEvents.Toast(hot ? "Delivered hot! +" + bonusPerHotMeal : "Delivered!");
        }

        void RestoreClock()
        {
            var c = GameClock.Instance;
            if (c != null && _clockSpeedBefore >= 0f) c.GameMinutesPerSecond = _clockSpeedBefore;
            _clockSpeedBefore = -1f;
        }

        protected override void OnVehicleWrecked(World.DrivableCar broken)
        {
            if (broken != car) return;
            _wantCar = false;
            Story.StoryEvents.Toast("The car broke down! Grab the meals off the back seat and run them to the doors - quick!");
        }

        protected override void OnStop()
        {
            _wantCar = false;
            RestoreClock();
            if (deliveries != null) foreach (var d in deliveries) if (d) d.Deactivate();
        }

        public override IEnumerator Outro()
        {
            yield return Say("Zain", "Three for three! And look - the street is emptying. Everyone's home.", 3.5f);
            // wait for the real Maghrib: the cannon (StoryCannonFx) and the Adhan
            var c = GameClock.Instance;
            if (c != null && c.HoursUntilMaghrib > 0f)
            {
                float before = c.GameMinutesPerSecond;
                if (c.HoursUntilMaghrib > 2f / 60f) c.SkipTo(c.Today.Maghrib - 2f / 60f);
                c.GameMinutesPerSecond = 1f;
                float t = 0f;
                while (c.HoursUntilMaghrib > 0f && t < 8f) { t += Time.deltaTime; yield return null; }
                c.GameMinutesPerSecond = before;
                if (Time.time - StoryCannonFx.LastFiredTime > 3f) StoryEvents.Subtitle("", "BOOM! The Iftar cannon. It's Maghrib!", 3.5f);
                yield return Wait(4.5f);
            }
            if (thanker != null)
            {
                yield return Say(thanker, "Ya wlad, you're still in the street at Maghrib? Come, a date and a glass of water - break your fast here, ahlan wa sahlan!", 5f);
                yield return Say(Nour, "Shokran, Tant Mary! Just one date... Allahumma laka sumtu.", 3.5f);
                yield return Say(thanker, "Kol sana wentom tayebeen. Ramadan is for all of us, ya habibi.", 3.5f);
            }
            if (giver != null) giver.openingLine = "Allah yekhallik ya habibi! All three families ate hot food tonight, thanks to you.";
            if (thanker != null) thanker.openingLine = "Kol sana wentom tayebeen, ya habibi. Rafik ate everything!";
            StoryEvents.Toast("Iftar, then the Taraweeh prayers. After that, everyone heads to Al-Hussein...");
            yield return Wait(2f);
        }
    }
}
