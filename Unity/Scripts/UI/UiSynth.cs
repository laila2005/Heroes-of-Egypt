using System;
using UnityEngine;

namespace HeroesOfEgypt.UI
{
    /// <summary>
    /// Sound effects made in code, so the game has feedback even though no audio files ship: bell-like chimes for rewards
    /// and lanterns, a Hijaz-scale fanfare for a new rank, soft UI ticks, and a deep boom for the Iftar cannon. A clip of
    /// the same name in Resources/HoE_Audio always wins (UiAudio loads that first). Real recordings (the Adhan, music)
    /// are never faked here.
    /// </summary>
    public static class UiSynth
    {
        const int Rate = 44100;

        public static AudioClip Make(string id)
        {
            switch (id)
            {
                case "Reward":          return Build(id, 0.6f, b => { Bell(b, 0.00f, 659.3f, 0.5f, 0.5f); Bell(b, 0.09f, 987.8f, 0.5f, 0.45f); });
                case "Pickup":          return Build(id, 0.18f, b => Pluck(b, 0f, 880f, 1320f, 0.15f, 0.45f));
                case "Lantern":         return Build(id, 0.95f, b => { float[] f = { 1046.5f, 1318.5f, 1568f, 2093f }; for (int i = 0; i < 4; i++) Bell(b, i * 0.065f, f[i], 0.6f, 0.32f); });
                case "RankUp":          return Build(id, 1.6f, b =>
                {
                    float[] f = { 587.3f, 622.3f, 740f, 880f, 1174.7f };            // D Hijaz: D Eb F# A D
                    for (int i = 0; i < 5; i++) Bell(b, i * 0.11f, f[i], 0.7f, 0.36f);
                    Bell(b, 0.6f, 587.3f, 1.0f, 0.3f); Bell(b, 0.6f, 880f, 1.0f, 0.24f); Bell(b, 0.6f, 1174.7f, 1.0f, 0.2f);
                });
                case "Offer":           return Build(id, 0.5f, b => { Bell(b, 0f, 880f, 0.35f, 0.25f); Bell(b, 0.12f, 1174.7f, 0.35f, 0.25f); });
                case "MissionComplete": return Build(id, 1.1f, b => { float[] f = { 784f, 987.8f, 1174.7f, 1568f }; for (int i = 0; i < 4; i++) Bell(b, i * 0.09f, f[i], 0.7f, 0.33f); });
                case "Toast":           return Build(id, 0.12f, b => Pluck(b, 0f, 1200f, 1200f, 0.09f, 0.18f));
                case "ChapterCard":     return Build(id, 1.8f, b => { Bell(b, 0f, 293.7f, 1.6f, 0.4f); Bell(b, 0.02f, 440f, 1.5f, 0.25f); });
                case "UiSelect":        return Build(id, 0.06f, b => Pluck(b, 0f, 1500f, 1500f, 0.05f, 0.22f));
                case "UiMove":          return Build(id, 0.04f, b => Pluck(b, 0f, 950f, 950f, 0.03f, 0.1f));
                case "UiBack":          return Build(id, 0.07f, b => Pluck(b, 0f, 700f, 560f, 0.06f, 0.2f));
                case "Tick":            return Build(id, 0.05f, b => Pluck(b, 0f, 1800f, 1800f, 0.03f, 0.15f));
                case "IftarCannon":     return Build(id, 2.2f, Boom);
                case "Shutter":         return Build(id, 0.22f, Shutter);
                default:                return null;
            }
        }

        static AudioClip Build(string id, float seconds, Action<float[]> draw)
        {
            var b = new float[Mathf.CeilToInt(seconds * Rate)];
            draw(b);
            float peak = 0f;
            foreach (var s in b) peak = Mathf.Max(peak, Mathf.Abs(s));
            if (peak > 0.9f) for (int i = 0; i < b.Length; i++) b[i] *= 0.9f / peak;
            var clip = AudioClip.Create("Synth_" + id, b.Length, 1, Rate, false);
            clip.SetData(b, 0);
            return clip;
        }

        /// <summary>A small bell: a few inharmonic partials, each fading at its own speed.</summary>
        static void Bell(float[] b, float start, float freq, float decay, float amp)
        {
            int s0 = (int)(start * Rate);
            float[] ratio = { 1f, 2.0f, 2.76f, 5.4f };
            float[] gain = { 1f, 0.35f, 0.22f, 0.08f };
            for (int i = s0; i < b.Length; i++)
            {
                float t = (i - s0) / (float)Rate;
                float attack = Mathf.Clamp01(t / 0.004f);
                float v = 0f;
                for (int k = 0; k < ratio.Length; k++)
                    v += Mathf.Sin(2f * Mathf.PI * freq * ratio[k] * t) * gain[k] * Mathf.Exp(-t / (decay / (1f + k * 0.8f)));
                b[i] += v * amp * attack;
            }
        }

        /// <summary>A short plucked tone that slides from one pitch to another.</summary>
        static void Pluck(float[] b, float start, float f0, float f1, float dur, float amp)
        {
            int s0 = (int)(start * Rate), n = (int)(dur * Rate);
            double phase = 0;
            for (int i = 0; i < n && s0 + i < b.Length; i++)
            {
                float t = i / (float)n;
                float f = Mathf.Lerp(f0, f1, t);
                phase += 2.0 * Math.PI * f / Rate;
                float env = Mathf.Clamp01(i / (0.003f * Rate)) * (1f - t) * (1f - t);
                b[s0 + i] += (float)Math.Sin(phase) * env * amp;
            }
        }

        /// <summary>A camera shutter: two quick clicks of bright noise.</summary>
        static void Shutter(float[] b)
        {
            var rnd = new System.Random(3);
            foreach (float start in new[] { 0f, 0.09f })
            {
                int s0 = (int)(start * Rate), n = (int)(0.035f * Rate);
                for (int i = 0; i < n && s0 + i < b.Length; i++)
                {
                    float t = i / (float)n;
                    b[s0 + i] += (float)(rnd.NextDouble() * 2.0 - 1.0) * (1f - t) * (1f - t) * 0.5f;
                }
            }
        }

        /// <summary>The cannon: a low thump and a rumble of filtered noise.</summary>
        static void Boom(float[] b)
        {
            var rnd = new System.Random(7);
            float lp = 0f;
            for (int i = 0; i < b.Length; i++)
            {
                float t = i / (float)Rate;
                float thump = Mathf.Sin(2f * Mathf.PI * Mathf.Lerp(70f, 38f, Mathf.Clamp01(t / 0.4f)) * t) * Mathf.Exp(-t / 0.35f);
                float noise = (float)(rnd.NextDouble() * 2.0 - 1.0);
                lp += (noise - lp) * Mathf.Lerp(0.25f, 0.02f, Mathf.Clamp01(t / 0.8f));
                b[i] = thump * 0.8f + lp * 1.6f * Mathf.Exp(-t / 0.6f) * Mathf.Clamp01(t / 0.01f);
            }
        }
    }
}
