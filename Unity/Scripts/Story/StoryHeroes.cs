using System.Collections.Generic;
using HeroesOfEgypt.Gameplay;
using HeroesOfEgypt.Players;
using UnityEngine;
using UnityEngine.InputSystem;

namespace HeroesOfEgypt.Story
{
    /// <summary>
    /// Story helpers for the two playable heroes (spawned by HeroJoinManager): who is playing, who is near a spot,
    /// locking controls for a cutscene line, moving both heroes for a "taxi ride".
    /// Zain is always player 1; Nour joins with a gamepad. In single player Nour is "on the phone".
    /// </summary>
    public static class StoryHeroes
    {
        /// <summary>The heroes in the game right now (1 or 2). A new list each call, so it is safe to loop over it
        /// while calling Zain / Nour / Count (which call All() too).</summary>
        public static List<HeroController> All()
        {
            var list = new List<HeroController>(2);
            var jm = HeroJoinManager.Instance;
            if (jm == null) return list;
            foreach (var p in jm.Players)
            {
                if (p == null) continue;
                var h = p.GetComponent<HeroController>();
                if (h != null) list.Add(h);
            }
            return list;
        }

        public static int Count => All().Count;

        public static HeroId IdOf(HeroController h)
        {
            var s = h ? h.GetComponent<HeroStats>() : null;
            if (s != null) return s.hero;
            var pi = h ? h.GetComponent<PlayerInput>() : null;
            return pi != null && pi.playerIndex == 1 ? HeroId.Nour : HeroId.Zain;
        }

        public static string NameOf(HeroController h) => IdOf(h) == HeroId.Nour ? "Nour" : "Zain";

        public static HeroController Find(HeroId id)
        {
            foreach (var h in All()) if (IdOf(h) == id) return h;
            return null;
        }

        public static HeroController Zain => Find(HeroId.Zain);
        public static HeroController Nour => Find(HeroId.Nour);
        public static bool NourPlaying => Nour != null;

        /// <summary>Speaker label for Nour's lines: herself when a second player has her, otherwise on the phone with Zain.</summary>
        public static string NourSpeaker => NourPlaying ? "Nour" : "Nour (on the phone)";

        public static HeroController Nearest(Vector3 p, out float dist)
        {
            HeroController best = null; dist = float.MaxValue;
            foreach (var h in All())
            {
                float d = Flat(h.transform.position, p);
                if (d < dist) { dist = d; best = h; }
            }
            return best;
        }

        public static bool AnyWithin(Vector3 p, float r) { Nearest(p, out float d); return d <= r; }

        public static int CountWithin(Vector3 p, float r)
        {
            int n = 0;
            foreach (var h in All()) if (Flat(h.transform.position, p) <= r) n++;
            return n;
        }

        /// <summary>Horizontal distance (heights differ a little on stairs and kerbs).</summary>
        public static float Flat(Vector3 a, Vector3 b) { a.y = 0f; b.y = 0f; return Vector3.Distance(a, b); }

        /// <summary>Hold every hero still with gravity off (a level change), or let them go.</summary>
        public static void HoldAll(bool held)
        {
            foreach (var h in All()) h.Held = held;
        }

        public static void LockAll(bool locked)
        {
            foreach (var h in All()) h.InputLocked = locked;
        }

        /// <summary>Stand up if seated, then teleport and face a direction.</summary>
        public static void Place(HeroController h, Vector3 pos, Quaternion rot)
        {
            if (h == null) return;
            if (h.CurrentSeat != null) h.StandUp();
            h.Teleport(pos + Vector3.up * 0.05f);
            var f = rot * Vector3.forward; f.y = 0f;
            if (f.sqrMagnitude > 0.01f) h.transform.rotation = Quaternion.LookRotation(f);
            // and the hero's own camera behind them, looking the same way (a player who joined before the level started
            // otherwise begins looking at their own face)
            var cam = h.cameraTransform ? h.cameraTransform.GetComponent<ThirdPersonCamera>() : null;
            if (cam) cam.LookYaw(h.transform.eulerAngles.y);
        }

        /// <summary>Zain to one spot, Nour to the other (or 1.5 m to Zain's right if no spot is given).</summary>
        public static void PlaceBoth(Transform zainSpot, Transform nourSpot)
        {
            foreach (var h in All())
            {
                bool nour = IdOf(h) == HeroId.Nour;
                var spot = nour ? (nourSpot ? nourSpot : zainSpot) : (zainSpot ? zainSpot : nourSpot);
                if (spot == null) continue;
                var pos = spot.position;
                if (nour && nourSpot == null) pos += spot.right * 1.5f;
                Place(h, pos, spot.rotation);
            }
        }

        /// <summary>Was the hero's own Jump / Sprint / Interact action used this frame (for the tutorial)?</summary>
        public static bool ActionPressed(HeroController h, string action)
        {
            var pi = h ? h.GetComponent<PlayerInput>() : null;
            var a = pi != null && pi.actions != null ? pi.actions.FindAction(action) : null;
            return a != null && a.WasPressedThisFrame();
        }
    }
}
