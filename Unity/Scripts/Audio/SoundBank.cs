using System.Collections.Generic;
using UnityEngine;

namespace HeroesOfEgypt.Audio
{
    /// <summary>
    /// The game's sound clips, loaded by name from Resources/HoE_Audio (Assets/_Project/Audio/Resources/HoE_Audio).
    /// Every clip there is original: synthesised by Tools/make_sfx.py (effects, engines, ambience) and
    /// Tools/make_music.py (music and stings). A missing clip just means silence, never an error.
    /// </summary>
    public static class SoundBank
    {
        static readonly Dictionary<string, AudioClip> Clips = new Dictionary<string, AudioClip>();
        static readonly Dictionary<string, AudioClip[]> Sets = new Dictionary<string, AudioClip[]>();

        public static AudioClip Get(string name)
        {
            if (string.IsNullOrEmpty(name)) return null;
            if (!Clips.TryGetValue(name, out var c)) Clips[name] = c = Resources.Load<AudioClip>("HoE_Audio/" + name);
            return c;
        }

        /// <summary>Numbered variations: prefix_1, prefix_2, ... (footsteps).</summary>
        public static AudioClip[] Set(string prefix)
        {
            if (Sets.TryGetValue(prefix, out var s)) return s;
            var list = new List<AudioClip>();
            for (int i = 1; i <= 12; i++)
            {
                var c = Get(prefix + "_" + i);
                if (c == null) break;
                list.Add(c);
            }
            return Sets[prefix] = list.ToArray();
        }

        static readonly Dictionary<string, int> LastPick = new Dictionary<string, int>();

        /// <summary>A random variation, never the same one twice in a row.</summary>
        public static AudioClip Pick(string prefix)
        {
            var s = Set(prefix);
            if (s.Length == 0) return null;
            if (s.Length == 1) return s[0];
            LastPick.TryGetValue(prefix, out int last);
            int i = Random.Range(0, s.Length - 1);
            if (i >= last) i++;
            LastPick[prefix] = i;
            return s[i];
        }

        /// <summary>A 3D source with sensible defaults: linear fade to silence at maxDistance (so far-away traffic
        /// never adds up to a wash), little Doppler.</summary>
        public static AudioSource Source3D(GameObject host, float minDistance, float maxDistance, bool loop = false, int priority = 128)
        {
            var s = host.AddComponent<AudioSource>();
            s.playOnAwake = false;
            s.loop = loop;
            s.spatialBlend = 1f;
            s.rolloffMode = AudioRolloffMode.Custom;
            s.minDistance = minDistance;
            s.maxDistance = maxDistance;
            s.SetCustomCurve(AudioSourceCurveType.CustomRolloff, Rolloff(minDistance / maxDistance));
            s.dopplerLevel = 0.25f;
            s.spread = 40f;
            s.priority = priority;
            return s;
        }

        /// <summary>Full volume up to minDistance, then roughly 1/distance, reaching zero at maxDistance.</summary>
        static AnimationCurve Rolloff(float minFrac)
        {
            minFrac = Mathf.Clamp(minFrac, 0.01f, 0.5f);
            var keys = new List<Keyframe> { new Keyframe(0f, 1f), new Keyframe(minFrac, 1f) };
            for (int i = 1; i <= 6; i++)
            {
                float d = Mathf.Lerp(minFrac, 1f, i / 6f);
                float v = Mathf.Min(1f, minFrac / d) * (1f - Mathf.Pow(i / 6f, 2f));
                keys.Add(new Keyframe(d, v));
            }
            var curve = new AnimationCurve(keys.ToArray());
            for (int i = 0; i < curve.length; i++) curve.SmoothTangents(i, 0f);
            return curve;
        }
    }
}
