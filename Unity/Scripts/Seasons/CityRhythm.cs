using HeroesOfEgypt.Core;
using UnityEngine;

namespace HeroesOfEgypt.Seasons
{
    /// <summary>
    /// The city's everyday and weekly routine as numbers other systems read:
    /// crowd and traffic density (0–1), how many shops are open, whether ful carts are out,
    /// and special moments (Gomaa prayer, the silent minutes after Iftar).
    /// Crowd/traffic spawners, shop shutters and ful carts read CityRhythm.Instance.
    /// </summary>
    public class CityRhythm : MonoBehaviour
    {
        public static CityRhythm Instance { get; private set; }

        [Tooltip("Minutes before Dhuhr that people walk to the mosques on Friday.")]
        [SerializeField] float gomaaWalkMinutes = 40f;
        [Tooltip("Length of the Friday sermon + prayer, in minutes after Dhuhr.")]
        [SerializeField] float gomaaPrayerMinutes = 45f;
        [Tooltip("Minutes of near-empty streets after Maghrib in Ramadan (everyone is eating Iftar).")]
        [SerializeField] float iftarSilenceMinutes = 45f;

        public float CrowdDensity { get; private set; }
        public float TrafficDensity { get; private set; }
        /// <summary>Fraction of ordinary shops open right now (0–1). Bakeries/pharmacies ignore this.</summary>
        public float ShopsOpenFraction { get; private set; }
        public bool FulCartsActive { get; private set; }
        public bool GomaaPrayerActive { get; private set; }
        public bool IftarSilence { get; private set; }
        public bool PreIftarRush { get; private set; }
        public string Moment { get; private set; } = "";

        void Awake()
        {
            if (Instance != null && Instance != this) { Destroy(gameObject); return; }
            Instance = this;
        }

        void OnDestroy() { if (Instance == this) Instance = null; }

        void Update()
        {
            var clock = GameClock.Instance;
            if (clock == null) return;
            bool ramadan = SeasonManager.Instance != null && SeasonManager.Instance.IsRamadan;
            Evaluate(clock.Hour, clock.IsFriday, ramadan, clock.Today);
        }

        void Evaluate(float h, bool friday, bool ramadan, SolarCalculator.DayTimes t)
        {
            float maghrib = t.Maghrib, dhuhr = t.Dhuhr, isha = t.Isha, fajr = t.Fajr;
            GomaaPrayerActive = friday && h >= dhuhr - gomaaWalkMinutes / 60f && h < dhuhr + gomaaPrayerMinutes / 60f;
            IftarSilence = ramadan && h >= maghrib && h < maghrib + iftarSilenceMinutes / 60f;
            PreIftarRush = ramadan && h >= maghrib - 1f && h < maghrib;

            // Ful & ta'ameya carts: every morning; in Ramadan they serve suhoor before Fajr instead.
            FulCartsActive = ramadan ? (h >= 0.5f && h < fajr) : (h >= 6f && h < 11.5f);

            if (ramadan) RamadanDay(h, friday, maghrib, isha, fajr);
            else if (friday) FridayDay(h, dhuhr);
            else NormalDay(h);
        }

        void NormalDay(float h)
        {
            Set(h < 6 ? 0.08f : h < 9 ? 0.55f : h < 14 ? 0.75f : h < 17 ? 0.8f : h < 23 ? 1.0f : 0.4f,
                h < 6 ? 0.05f : h < 10 ? 0.95f : h < 14 ? 0.7f : h < 18 ? 0.95f : h < 23 ? 0.75f : 0.3f,
                h < 9 ? 0.1f : h < 10.5f ? 0.6f : h < 23.5f ? 1.0f : 0.2f,
                h < 6 ? "Night" : h < 11.5f ? "Morning: ful carts, people going to work" : h < 17 ? "Busy day" : "Evening out");
        }

        void FridayDay(float h, float dhuhr)
        {
            float walkStart = dhuhr - gomaaWalkMinutes / 60f;
            float prayerEnd = dhuhr + gomaaPrayerMinutes / 60f;
            if (h < walkStart)
                Set(h < 9 ? 0.05f : 0.2f, h < 9 ? 0.03f : 0.12f, 0.1f, "Friday morning: families sleep in, big Friday breakfast at home");
            else if (h < prayerEnd)
                Set(0.35f, 0.05f, 0.05f, "Gomaa prayer: men at the mosques, prayer mats on the pavement");
            else if (h < 17.5f)
                Set(0.06f, 0.06f, 0.12f, "After Gomaa: empty, quiet streets, most shops closed");
            else
                Set(0.5f, 0.4f, 0.35f, "Friday evening: families on the Corniche, cafés filling up");
        }

        void RamadanDay(float h, bool friday, float maghrib, float isha, float fajr)
        {
            if (IftarSilence)
                Set(0.03f, 0.03f, 0.05f, "Iftar: the streets go silent and golden");
            else if (PreIftarRush)
                Set(0.6f, 1.0f, 0.8f, "Last hour before Iftar: the craziest traffic of the year");
            else if (h >= maghrib || h < 2.5f)   // from after the Iftar silence until 02:30
                Set(1.0f, 0.7f, 1.0f, h >= maghrib && h < isha + 1.5f ? "After Iftar: Taraweeh crowds and lanterns" : "Ramadan night: El-Moez and Al-Hussein packed");
            else if (h < fajr)
                Set(0.35f, 0.2f, 0.5f, "Suhoor: ful carts and the Mesaharaty's drum");
            else if (h < 10f)
                Set(0.1f, 0.15f, 0.1f, "Ramadan morning: the city sleeps late");
            else
                Set(friday ? 0.3f : 0.55f, friday ? 0.3f : 0.6f, friday ? 0.2f : 0.7f, "Ramadan day: shops and Ramadan offers");
        }

        void Set(float crowd, float traffic, float shops, string moment)
        {
            CrowdDensity = crowd; TrafficDensity = traffic; ShopsOpenFraction = shops; Moment = moment;
        }
    }
}
