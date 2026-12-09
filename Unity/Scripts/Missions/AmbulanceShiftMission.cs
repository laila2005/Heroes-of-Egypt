using System.Collections;
using HeroesOfEgypt.Core;
using HeroesOfEgypt.Story;
using UnityEngine;

namespace HeroesOfEgypt.Missions
{
    /// <summary>
    /// AMBULANCE SHIFT (وردية الإسعاف) - 2 Ramadan, Tuesday 9 February 2027, the afternoon rush hour in the rain, Downtown.
    /// Zain's volunteer shift with the Civil Defence ambulance from the Downtown Emergency Hospital: three patients
    /// along Downtown's wide streets to its bay before the shift ends (about 12 real minutes). The calls themselves are the free-roam
    /// AmbulanceCallMission (dispatch, the patient on the kerb, the hospital bay); this level counts its deliveries, keeps
    /// the shift clock and makes it rain (wet roads, longer braking). The shift runs out = the level starts again.
    /// Stars by time.
    /// </summary>
    public class AmbulanceShiftMission : StoryMission
    {
        [Tooltip("The free-roam ambulance calls (its ambulance is the one the heroes drive).")]
        public AmbulanceCallMission calls;
        [Tooltip("Where the ambulance waits when the shift starts (the heroes start beside it).")]
        public Transform ambulanceSpot;
        public int patients = 3;
        [Tooltip("Real minutes until the shift ends (the pause menu does not count).")]
        public float shiftMinutes = 14f;
        [Tooltip("During the shift every call is at most this far from the ambulance (metres): first Downtown, then near the hospital.")]
        public float callRadius = 750f;
        [Tooltip("Seconds between calls during the shift (free roam waits longer).")]
        public float pauseBetweenCalls = 6f;
        public Weather weather = Weather.Rain;

        static readonly string[] CallPrefixes = { "Ambulance call waiting: ", "Ambulance call: " };
        int _delivered;
        float _left, _callPauseBefore = -1f, _callRadiusBefore = -1f;
        bool _running, _warned;
        readonly WeatherHold _weather = new WeatherHold();

        protected override bool Urgent => true;

        void Reset()
        {
            missionId = "ambulance_shift"; title = "Ambulance Shift"; titleArabic = "وردية الإسعاف";
            briefing = "Zain's volunteer shift with the ambulance: three patients to the hospital before the shift ends, in the rain.";
            district = "Downtown"; reputationReward = 120;
            twoStarSeconds = 660f; threeStarSeconds = 480f;
        }

        /// <summary>Above the call itself: one HUD line with the shift clock and what the call needs now.</summary>
        public override int HudPriority => 20;

        public override string Objective
        {
            get
            {
                if (!_running || State != MissionState.Active) return base.Objective;
                string shift = $"Shift: {_delivered}/{patients} patients - {StoryLevels.Clock(Mathf.Max(1f, _left))} left";
                var amb = calls ? calls.ambulance : null;
                string now;
                if (calls != null && calls.State == MissionState.Active)
                {
                    now = calls.Objective ?? "";
                    foreach (var prefix in CallPrefixes)
                        if (now.StartsWith(prefix)) { now = now.Substring(prefix.Length); break; }
                }
                else if (amb != null && amb.Driver == null) now = "get in the ambulance";
                else now = "drive on, dispatch is sending the next call";
                return $"{title}: {shift}  ·  {now}";
            }
        }

        public override Transform ObjectiveTarget
        {
            get
            {
                if (State != MissionState.Active) return null;
                if (!_running) return base.ObjectiveTarget;
                if (calls != null && calls.State == MissionState.Active) return calls.ObjectiveTarget;
                var amb = calls ? calls.ambulance : null;
                return amb != null && amb.Driver == null ? amb.transform : null;
            }
        }

        public override void ResetScene()
        {
            _running = false; _warned = false; _delivered = 0;
            _weather.Set(weather);
            if (calls == null) return;
            if (calls.State == MissionState.Active) calls.ResetMission();      // a call left over from free roam
            ParkVehicle(calls.ambulance, ambulanceSpot);
        }

        public override void OnChapterExit()
        {
            if (!RestartingThisLevel) _weather.Restore();
        }

        protected override IEnumerator Run()
        {
            var amb = calls ? calls.ambulance : null;
            if (amb == null) { SetStep("No ambulance in this scene"); yield return Wait(2f); yield break; }

            // 1) the radio before the shift
            SetStep("Get in the ambulance - your shift starts now", amb.transform);
            yield return Say("Dispatch (radio)", "Ambulance 12, good afternoon Zain. Rain all over Downtown and everyone is racing home before Iftar. Three patients are waiting - drive carefully!", 6f);
            yield return Say(Nour, StoryHeroes.NourPlaying ? "I'll ride with you and talk to the patients. Wet roads - brake early!"
                                                          : "Wet roads, Zain - brake early. Call me when the shift is over!", 3.5f);

            // 2) the shift: three deliveries before the clock runs out
            _delivered = 0; _left = shiftMinutes * 60f; _running = true;
            if (_callPauseBefore < 0f) _callPauseBefore = calls.pauseBetweenCalls;
            if (_callRadiusBefore < 0f) _callRadiusBefore = calls.maxCallDistance;
            calls.pauseBetweenCalls = pauseBetweenCalls;
            calls.maxCallDistance = callRadius;
            calls.CallSoon(3f);
            Mission.AnyStateChanged += OnCallChanged;
            StoryEvents.Toast($"Shift started: {patients} patients in {Mathf.RoundToInt(shiftMinutes)} minutes");
            while (_delivered < patients)
            {
                _left -= Time.deltaTime;
                if (_left <= 0f)
                {
                    _running = false;
                    Fail("The shift ended before every patient reached the hospital - try again!");
                    yield break;
                }
                if (_left < 60f && !_warned) { _warned = true; StoryEvents.Toast("One minute left on the shift!"); }
                yield return null;
            }
            _running = false;
            RestoreCalls();
            SetStep("Shift over", null);
            yield return Say("Dispatch (radio)", "Ambulance 12, that's three. Shift over - well done, and Ramadan Kareem!", 4.5f);
        }

        void OnCallChanged(Mission m)
        {
            if (!_running || m != calls || m.State != MissionState.Completed) return;
            _delivered++;
            // the hospital's mechanics patch up the ambulance while the patient is wheeled in: a dented van starts every call
            // fresh, so one bad corner does not end the whole shift (a crash still slows you down until the next delivery)
            var amb = calls ? calls.ambulance : null;
            if (amb != null && amb.condition < 100f)
            {
                amb.Repair();
                if (_delivered < patients) StoryEvents.Toast("The hospital mechanics patched up the ambulance");
            }
            if (_delivered < patients) StoryEvents.Toast($"Shift: {_delivered}/{patients} patients - {StoryLevels.Clock(_left)} left");
        }

        void RestoreCalls()
        {
            Mission.AnyStateChanged -= OnCallChanged;
            if (calls != null && _callPauseBefore >= 0f) calls.pauseBetweenCalls = _callPauseBefore;
            if (calls != null && _callRadiusBefore >= 0f) calls.maxCallDistance = _callRadiusBefore;
            if (calls != null && _callPauseBefore >= 0f) calls.Hush(calls.pauseBetweenCalls);   // the shift is over: a breather
            _callPauseBefore = -1f; _callRadiusBefore = -1f;
        }

        protected override void OnVehicleWrecked(World.DrivableCar car)
        {
            if (calls == null || car != calls.ambulance) return;
            Fail("The ambulance broke down - another crew had to take your patients. Drive carefully and try again!");
        }

        protected override void OnStop()
        {
            _running = false;
            RestoreCalls();
        }

        void OnDestroy() => Mission.AnyStateChanged -= OnCallChanged;

        public override IEnumerator Outro()
        {
            yield return Say("Zain", "Three patients, three families who will break their fast at home tonight. Al-hamdu lillah.", 4f);
            yield return Say(Nour, "And now YOUR Iftar. Your mum said: if you're late, Gedo eats your share of qatayef!", 4f);
            StoryEvents.Toast("Home to Talaat Harb Square before the Adhan...");
            yield return Wait(1.5f);
        }
    }
}
