using System;
using UnityEngine;

namespace HeroesOfEgypt.Core
{
    /// <summary>
    /// Sun position, sunrise/sunset and prayer times for a place on Earth (NOAA solar equations).
    /// Accurate to a minute or two, which is plenty for gameplay.
    /// Prayer angles follow the Egyptian General Authority of Survey: Fajr 19.5°, Isha 17.5°.
    /// </summary>
    public static class SolarCalculator
    {
        public struct DayTimes
        {
            public float Fajr, Sunrise, Dhuhr, Asr, Maghrib, Isha; // local hours, e.g. 17.25 = 17:15
        }

        const double Deg = 180.0 / Math.PI;
        const double Rad = Math.PI / 180.0;

        static void SolarTerms(DateTime date, double hourUtc, out double eqTimeMin, out double declRad)
        {
            double gamma = 2.0 * Math.PI / 365.0 * (date.DayOfYear - 1 + (hourUtc - 12.0) / 24.0);
            eqTimeMin = 229.18 * (0.000075 + 0.001868 * Math.Cos(gamma) - 0.032077 * Math.Sin(gamma)
                                  - 0.014615 * Math.Cos(2 * gamma) - 0.040849 * Math.Sin(2 * gamma));
            declRad = 0.006918 - 0.399912 * Math.Cos(gamma) + 0.070257 * Math.Sin(gamma)
                      - 0.006758 * Math.Cos(2 * gamma) + 0.000907 * Math.Sin(2 * gamma)
                      - 0.002697 * Math.Cos(3 * gamma) + 0.00148 * Math.Sin(3 * gamma);
        }

        /// <summary>Hour angle (degrees) at which the sun is at <paramref name="altitudeDeg"/>. NaN if never reached.</summary>
        static double HourAngleFor(double altitudeDeg, double latRad, double declRad)
        {
            double cosH = (Math.Sin(altitudeDeg * Rad) - Math.Sin(latRad) * Math.Sin(declRad)) /
                          (Math.Cos(latRad) * Math.Cos(declRad));
            if (cosH < -1 || cosH > 1) return double.NaN;
            return Math.Acos(cosH) * Deg;
        }

        public static DayTimes GetDayTimes(DateTime localDate, double latitude, double longitude, double utcOffsetHours)
        {
            SolarTerms(localDate, 12.0 - utcOffsetHours, out double eq, out double decl);
            double lat = latitude * Rad;
            double noonLocalMin = 720 - 4 * longitude - eq + utcOffsetHours * 60;

            float Before(double alt) => (float)((noonLocalMin - 4 * HourAngleFor(alt, lat, decl)) / 60.0);
            float After(double alt) => (float)((noonLocalMin + 4 * HourAngleFor(alt, lat, decl)) / 60.0);

            // Asr (standard): shadow length = object length + noon shadow length
            double asrAlt = Math.Atan(1.0 / (1.0 + Math.Tan(Math.Abs(lat - decl)))) * Deg;

            return new DayTimes
            {
                Fajr = Before(-19.5),
                Sunrise = Before(-0.833),
                Dhuhr = (float)(noonLocalMin / 60.0) + 2f / 60f,
                Asr = After(asrAlt),
                Maghrib = After(-0.833) + 2f / 60f,
                Isha = After(-17.5),
            };
        }

        /// <summary>Sun elevation and azimuth (degrees; azimuth clockwise from north) at a local date/time.</summary>
        public static void GetSunPosition(DateTime localTime, double latitude, double longitude, double utcOffsetHours,
                                          out float elevationDeg, out float azimuthDeg)
        {
            double hourLocal = localTime.TimeOfDay.TotalHours;
            SolarTerms(localTime, hourLocal - utcOffsetHours, out double eq, out double decl);
            double lat = latitude * Rad;
            double timeOffset = eq + 4 * longitude - 60 * utcOffsetHours;
            double trueSolarMin = hourLocal * 60 + timeOffset;
            double ha = (trueSolarMin / 4.0 - 180.0) * Rad;

            double cosZen = Math.Sin(lat) * Math.Sin(decl) + Math.Cos(lat) * Math.Cos(decl) * Math.Cos(ha);
            cosZen = Math.Max(-1, Math.Min(1, cosZen));
            double zen = Math.Acos(cosZen);
            elevationDeg = (float)(90 - zen * Deg);

            double sinZen = Math.Max(1e-6, Math.Sin(zen));
            double cosAz = (Math.Sin(lat) * Math.Cos(zen) - Math.Sin(decl)) / (Math.Cos(lat) * sinZen);
            cosAz = Math.Max(-1, Math.Min(1, cosAz));
            double az = 180 - Math.Acos(cosAz) * Deg;   // morning: east of south
            if (ha > 0) az = 360 - az;                   // afternoon: sun in the west
            azimuthDeg = (float)((az % 360 + 360) % 360);
        }

        public static string ToClock(float hours)
        {
            if (float.IsNaN(hours)) return "--:--";
            int total = Mathf.RoundToInt(hours * 60f);
            total = ((total % 1440) + 1440) % 1440;
            return $"{total / 60:00}:{total % 60:00}";
        }
    }
}
