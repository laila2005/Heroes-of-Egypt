using System.Collections;
using HeroesOfEgypt.Story;
using HeroesOfEgypt.World;
using UnityEngine;

namespace HeroesOfEgypt.Missions
{
    /// <summary>
    /// AIR AMBULANCE (الإسعاف الطائر) - 4 Ramadan, mid-afternoon. A worker fell from the scaffolding at a building site at the
    /// foot of the Moqattam and every road is jammed with the rush home before Iftar, so the hospital sends the air
    /// ambulance. From Al-Hussein University Hospital's helipad: take off, fly over the city to the site (its orange smoke
    /// shows the wind), land inside the coned landing zone in the gusts off the cliff, carry Amm Ragab aboard on the
    /// stretcher, fly him back and land on the hospital pad before the clock runs out. Stars by time.
    /// </summary>
    public class AirAmbulanceMission : StoryMission
    {
        [Header("The helicopter")]
        public DrivableCar helicopter;
        [Tooltip("Where it waits on the hospital helipad at the start.")]
        public Transform helicopterSpot;

        [Header("The building site")]
        public Transform landingZone;
        public float landingRadius = 9f;
        public StoryInteractable patient;
        public string patientName = "Amm Ragab";
        public string foremanName = "Hagg Sobhy (the foreman)";
        [Tooltip("Turns to show the wind (its sock points downwind).")]
        public Transform windsock;
        public ParticleSystem smoke;

        [Header("Back at the hospital")]
        public Transform hospitalPad;
        public float padRadius = 9f;

        [Header("Time and wind")]
        [Tooltip("Real minutes from the call until the patient must be at the hospital.")]
        public float minutes = 8f;
        [Tooltip("Strongest gust by the cliff (m/s); a third of it over the city.")]
        public float gust = 4.5f;
        [Tooltip("The helicopter must be this close to the patient to carry him aboard (metres).")]
        public float carryDistance = 45f;

        Helicopter _heli;
        Vector3 _patientHome; Quaternion _patientRot; bool _homeSaved;
        float _left, _t, _nextHint;
        bool _running, _warned, _windOn;
        Vector3 _wind;

        protected override bool Urgent => true;

        void Reset()
        {
            missionId = "air_ambulance"; title = "Air Ambulance"; titleArabic = "الإسعاف الطائر";
            briefing = "A worker fell at a building site by the Moqattam and the roads are jammed: fly the air ambulance to him and back.";
            district = "Al-Hussein / Moqattam"; reputationReward = 150;
            twoStarSeconds = 480f; threeStarSeconds = 300f;
        }

        Helicopter Heli => _heli ? _heli : (_heli = helicopter ? helicopter.GetComponent<Helicopter>() : null);
        static string Km(float metres) => metres >= 1000f ? $"{metres / 1000f:0.0} km" : $"{Mathf.RoundToInt(metres / 10f) * 10} m";
        string TimeLeft => StoryLevels.Clock(Mathf.Max(1f, _left)) + " left";
        bool LandedIn(Transform where, float radius) =>
            Heli != null && Heli.Landed && where != null && StoryHeroes.Flat(helicopter.transform.position, where.position) <= radius;

        void SaveHome()
        {
            if (_homeSaved || patient == null) return;
            _homeSaved = true;
            _patientHome = patient.transform.position; _patientRot = patient.transform.rotation;
        }

        public override void ResetScene()
        {
            _running = false; _warned = false; _windOn = false;
            SaveHome();
            if (patient != null)
            {
                patient.gameObject.SetActive(true);
                patient.transform.SetPositionAndRotation(_patientHome, _patientRot);
                patient.ResetUses(); patient.usable = false;
            }
            ParkVehicle(helicopter, helicopterSpot);
            if (Heli != null && helicopterSpot != null) Heli.ResetTo(helicopterSpot.position, helicopterSpot.rotation);
        }

        // ---------------- the wind: gusts off the cliff, shown by the windsock and the smoke ----------------

        void Update()
        {
            _t += Time.deltaTime;
            var dir = Quaternion.Euler(0f, 35f * Mathf.Sin(_t * 0.13f) + 60f, 0f) * Vector3.forward;      // mostly from the south-west
            float strength = gust * (0.55f + 0.45f * Mathf.Sin(_t * 0.9f) * Mathf.Sin(_t * 0.37f + 1f));
            _wind = dir * Mathf.Max(0f, strength);
            if (windsock) windsock.rotation = Quaternion.Slerp(windsock.rotation, Quaternion.LookRotation(dir), Time.deltaTime * 2f);
            if (smoke)
            {
                var v = smoke.velocityOverLifetime;
                v.enabled = true; v.space = ParticleSystemSimulationSpace.World;
                v.x = _wind.x * 0.8f; v.z = _wind.z * 0.8f; v.y = 1.2f;
            }
            if (Heli == null) return;
            if (!_windOn) { Heli.wind = Vector3.zero; return; }
            float near = landingZone ? StoryHeroes.Flat(helicopter.transform.position, landingZone.position) : 999f;
            Heli.wind = _wind * Mathf.Lerp(1f, 0.33f, Mathf.InverseLerp(150f, 450f, near));
        }

        // ---------------- the flight ----------------

        protected override IEnumerator Run()
        {
            if (helicopter == null || Heli == null || landingZone == null || hospitalPad == null || patient == null)
            {
                SetStep("The air ambulance is not in this scene"); yield return Wait(2f); yield break;
            }

            // 1) the call
            SetStep("Get in the air ambulance on the hospital helipad", helicopter.transform);
            yield return Say("Hospital dispatch (radio)", "Air ambulance: a worker fell from the scaffolding at a building site at the foot of the Moqattam. Every road is jammed before Iftar - you're his fastest way here.", 6.5f);
            yield return Say(Nour, StoryHeroes.NourPlaying ? "The stretcher is strapped in. Watch the wind by the cliff - the orange smoke shows which way it blows!"
                                                          : "They say it's gusty by the Moqattam, Zain. Land into the wind - the smoke will tell you which way!", 4.5f);

            // 2) the clock starts: take off
            _left = minutes * 60f; _running = true; _windOn = true;
            StoryEvents.Toast($"Bring {patientName} to the hospital within {Mathf.RoundToInt(minutes)} minutes");
            SetStep("Take off", helicopter.transform);
            while (helicopter.Driver == null || Heli.Landed)
            {
                if (TimeUp()) yield break;
                SetStepText(helicopter.Driver == null ? $"{TimeLeft}: get in the air ambulance" : $"{TimeLeft}: take off - hold Space to climb");
                yield return null;
            }

            // 3) fly to the site and land inside the cones
            SetStep("Fly to the building site by the Moqattam", landingZone);
            while (!LandedIn(landingZone, landingRadius))
            {
                if (TimeUp()) yield break;
                float d = StoryHeroes.Flat(helicopter.transform.position, landingZone.position);
                if (Heli.Landed && d < 160f && Time.time > _nextHint)
                {
                    _nextHint = Time.time + 6f;
                    StoryEvents.Toast("Land on the white H inside the cones - lift off and try again");
                }
                SetStepText(d > 180f ? $"{TimeLeft}: fly to the building site, {Km(d)}" : $"{TimeLeft}: land on the H inside the cones - watch the smoke for the wind");
                yield return null;
            }
            StoryEvents.Toast("Good landing!");
            StoryEvents.Subtitle(foremanName, "Over here! He fell from the second floor - he can't stand on his leg. Allah yekhallikom, quickly!", 5f);

            // 4) the patient: out of the helicopter, onto the stretcher, aboard
            patient.ResetUses(); patient.usable = true;
            SetStep($"Get out and help {patientName} onto the stretcher", patient.transform);
            while (true)
            {
                if (TimeUp()) yield break;
                bool close = StoryHeroes.Flat(helicopter.transform.position, patient.transform.position) <= carryDistance;
                patient.prompt = close ? $"Help {patientName} onto the stretcher" : $"{patientName}: land the helicopter closer first";
                if (patient.UseCount > 0)
                {
                    patient.ResetUses();
                    if (close) break;
                    StoryEvents.Toast("Land the helicopter closer first - he can't be carried that far");
                }
                SetStepText(helicopter.Driver != null ? $"{TimeLeft}: get out (E) and go to {patientName}" : $"{TimeLeft}: help {patientName} onto the stretcher");
                yield return null;
            }
            patient.usable = false;
            yield return FadeAround(() => patient.gameObject.SetActive(false), 0.4f, 0.5f);
            StoryEvents.Subtitle(patientName, "Allah yekhallik ya ibni... Tell my wife not to worry - I'll be home for Suhoor, inshallah.", 4.5f);
            StoryEvents.Toast($"{patientName} is aboard - fly him to the hospital!");

            // 5) back to the hospital pad
            SetStep($"Fly {patientName} back to the hospital helipad", hospitalPad);
            while (!LandedIn(hospitalPad, padRadius))
            {
                if (TimeUp()) yield break;
                float d = StoryHeroes.Flat(helicopter.transform.position, hospitalPad.position);
                string how = helicopter.Driver == null ? "get back in and fly" : "fly";
                SetStepText(d > 180f ? $"{TimeLeft}: {how} {patientName} to the hospital, {Km(d)}" : $"{TimeLeft}: land on the hospital helipad");
                yield return null;
            }
            _running = false; _windOn = false;
            SetStep($"{patientName} is in safe hands", null);
            yield return Say("Dr. Hoda (emergency)", "We'll take it from here - a broken leg, he'll be fine. Beautiful flying, both of you!", 4.5f);
        }

        /// <summary>Count the clock down; at zero the level fails (true = stop).</summary>
        bool TimeUp()
        {
            _left -= Time.deltaTime;
            if (_left < 60f && !_warned) { _warned = true; StoryEvents.Toast("One minute left - hurry!"); }
            if (_left > 0f) return false;
            _running = false; _windOn = false;
            Fail("The ground ambulance got through the traffic first this time - try again, faster!");
            return true;
        }

        protected override void OnStop()
        {
            _running = false; _windOn = false;
            if (Heli != null) Heli.wind = Vector3.zero;
            if (patient != null) patient.usable = false;
        }

        public override IEnumerator Outro()
        {
            yield return Say("Zain", "From the scaffolding to the hospital in minutes. Iftar tastes different tonight.", 4f);
            yield return Say(Nour, StoryHeroes.NourPlaying ? "Next time I fly both ways. Deal?" : "Next time I fly both ways, Zain. Deal?", 3.5f);
            yield return Say(Nour, "Yalla - Iftar is in two hours! And Rayes Sayed called: he needs us on the Nile one night before Ramadan ends.", 4.5f);
            StoryEvents.Toast("Three weeks later - suhoor time on the Nile...");
            yield return Wait(1f);
        }
    }
}
