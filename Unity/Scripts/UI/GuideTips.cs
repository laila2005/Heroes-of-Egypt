using System.Collections.Generic;
using HeroesOfEgypt.Gameplay;
using HeroesOfEgypt.Missions;
using HeroesOfEgypt.Players;
using HeroesOfEgypt.World;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.UI;

namespace HeroesOfEgypt.UI
{
    /// <summary>
    /// Just-in-time tips instead of a wall of tutorial text: each one appears the first time it is useful (next to a car,
    /// the first hidden lantern, low energy, a second player joining...), shows the right keys for that player's
    /// keyboard or gamepad, slides away after a few seconds or as soon as you do it, and never comes back. One at a
    /// time, never during dialogue, cutscenes or the pause menu. Off when GameSettings.Guidance is Off.
    /// </summary>
    public class GuideTips : MonoBehaviour
    {
        class Tip
        {
            public string id, text;
            public string[] keys, padKeys;
            public System.Func<HeroController, bool> when;       // the moment it helps
            public System.Func<HeroController, bool> done;       // you did it: hide early
        }

        Canvas _canvas;
        RectTransform _card;
        CanvasGroup _group;
        Text _text;
        RectTransform _keys;
        UiPalette _pal;
        readonly List<Tip> _tips = new List<Tip>();
        readonly Queue<(Tip tip, PlayerInput who)> _queue = new Queue<(Tip, PlayerInput)>();
        (Tip tip, PlayerInput who) _showing;
        float _shownAt = -100f, _hiddenAt = -100f, _nextScan, _playStart;
        static readonly Collider[] Hits = new Collider[48];

        const string Prefix = "HoE_Tip_";

        public static bool Seen(string id) => PlayerPrefs.GetInt(Prefix + id, 0) == 1;
        static void MarkSeen(string id) { if (HeroReputation.Sandbox) return; PlayerPrefs.SetInt(Prefix + id, 1); PlayerPrefs.Save(); }

        /// <summary>Show every tip again (Settings).</summary>
        public static void ResetAll()
        {
            foreach (var id in new[] { "follow", "map", "vehicle", "heli", "boat", "deed", "lantern", "photo", "energy", "coop", "sit" }) PlayerPrefs.DeleteKey(Prefix + id);
            PlayerPrefs.Save();
        }

        void Awake()
        {
            _playStart = Time.time;
            Define();
        }

        void Define()
        {
            bool Near<T>(HeroController h, float r) where T : Component
            {
                int n = Physics.OverlapSphereNonAlloc(h.transform.position, r, Hits, ~0, QueryTriggerInteraction.Collide);
                for (int i = 0; i < n; i++) if (Hits[i] && Hits[i].GetComponentInParent<T>()) return true;
                return false;
            }
            bool HasGoal() { foreach (var m in MissionManager.Active) if (m && m.ObjectiveTarget) return true; return false; }

            _tips.Add(new Tip { id = "follow", keys = new[] { "M" }, padKeys = new[] { "View" },
                text = "Follow the arrows on the street to your goal. The full map is on M.",
                when = h => HasGoal() && !h.CurrentVehicle && ObjectiveGuide.TrailVisible });
            _tips.Add(new Tip { id = "deed", keys = new[] { "E" }, padKeys = new[] { "X" },
                text = "Someone needs a hand - walk up and press it to help. Good deeds in a row build your streak.",
                when = h => !h.CurrentVehicle && Near<DeedGiver>(h, 14f) });
            _tips.Add(new Tip { id = "vehicle", keys = new[] { "E" }, padKeys = new[] { "X" },
                text = "Get in with E. W / S to drive, A / D to steer, Space for the handbrake, H for the horn.",
                when = h => !h.CurrentVehicle && (h.NearestPrompt() ?? "").StartsWith("Drive"),
                done = h => h.CurrentVehicle });
            _tips.Add(new Tip { id = "heli", keys = new[] { "Space", "Shift" }, padKeys = new[] { "RT", "LT" },
                text = "Climb and descend. Fly with the stick or W A S D. E lands her by herself - E again (or climbing) cancels the landing.",
                when = h => h.IsDriving && h.CurrentVehicle.IsAircraft });
            _tips.Add(new Tip { id = "boat", keys = new[] { "E" }, padKeys = new[] { "X" },
                text = "Steer to the dock or close to the bank, slow down, then step off.",
                when = h => h.IsDriving && h.CurrentVehicle.IsBoat });
            _tips.Add(new Tip { id = "lantern", keys = new string[0], padKeys = new string[0],
                text = "A hidden fanous is close - look for its glow and walk into it to take it.",
                when = h => !h.CurrentVehicle && Near<HiddenLantern>(h, 10f) });
            _tips.Add(new Tip { id = "photo", keys = new[] { "E" }, padKeys = new[] { "X" },
                text = "A photo stand: take a picture for your album and learn something about the place.",
                when = h => !h.CurrentVehicle && Near<PhotoSpot>(h, 6f) });
            _tips.Add(new Tip { id = "energy", keys = new[] { "E" }, padKeys = new[] { "X" },
                text = "Running low on energy. Sit at an ahwa - press it on a chair - and it comes back.",
                when = h => { var s = h.GetComponent<HeroStats>(); return s && s.energy < 28f && !h.CurrentVehicle; },
                done = h => h.CurrentSeat != null });
            _tips.Add(new Tip { id = "map", keys = new[] { "M" }, padKeys = new[] { "View" },
                text = "The map of Cairo: your goal, helipads, the Nile boats, photo stands and more.",
                when = h => Time.time - _playStart > 150f });
            _tips.Add(new Tip { id = "coop", keys = new string[0], padKeys = new string[0],
                text = HeroesOfEgypt.Story.StoryText.Mirror("Nour joined! Helping people together earns a x1.2 teamwork bonus."),
                when = h => HeroJoinManager.Instance && HeroJoinManager.Instance.Players.Count > 1 });
        }

        void Update()
        {
            if (_pal != UiTheme.Current || !_canvas) Build();
            bool blocked = UiBlockers.AnyOpen || PauseMenu.IsPaused || GameSettings.Guidance == GameSettings.GuidanceMode.Off;

            // look for a tip that helps right now (once a second)
            if (!blocked && Time.unscaledTime >= _nextScan)
            {
                _nextScan = Time.unscaledTime + 1f;
                var jm = HeroJoinManager.Instance;
                if (jm != null)
                    foreach (var pi in jm.Players)
                    {
                        var h = pi ? pi.GetComponent<HeroController>() : null;
                        if (!h) continue;
                        foreach (var t in _tips)
                        {
                            if (Seen(t.id) || IsQueued(t)) continue;
                            bool now; try { now = t.when(h); } catch { now = false; }
                            if (now) _queue.Enqueue((t, pi));
                        }
                    }
            }

            // show / hide
            float since = Time.unscaledTime - _shownAt;
            if (_showing.tip != null)
            {
                var h = _showing.who ? _showing.who.GetComponent<HeroController>() : null;
                bool did = false;
                try { did = _showing.tip.done != null && h && _showing.tip.done(h); } catch { }
                if (since > 8f || (did && since > 1.2f) || blocked) { _showing = default; _hiddenAt = Time.unscaledTime; }
            }
            else if (!blocked && _queue.Count > 0 && Time.unscaledTime - _hiddenAt > 2.5f)
            {
                var next = _queue.Dequeue();
                var nh = next.who ? next.who.GetComponent<HeroController>() : null;
                bool still = false;
                try { still = nh && next.tip.when(nh); } catch { }
                if (still)                                                        // still useful right now: show it (once ever)
                {
                    _showing = next;
                    MarkSeen(next.tip.id);
                    Show(_showing.tip, _showing.who);
                }
            }
            // slide in from the left with an ease-out, fade away
            float a = _group.alpha, goal = _showing.tip != null ? 1f : 0f;
            _group.alpha = Mathf.MoveTowards(a, goal, Time.unscaledDeltaTime * (goal > a ? 5f : 3f));
            float e = 1f - Mathf.Pow(1f - Mathf.Clamp01((Time.unscaledTime - _shownAt) / 0.45f), 3f);
            var vp = ViewportOf(_showing.who);
            _card.anchorMin = _card.anchorMax = new Vector2(vp.xMin, vp.yMin + vp.height * 0.5f);
            _card.anchoredPosition = new Vector2(Mathf.Lerp(-40f, 24f, _showing.tip != null ? e : 1f), 40f);
        }

        bool IsQueued(Tip t) { if (_showing.tip == t) return true; foreach (var q in _queue) if (q.tip == t) return true; return false; }

        static Rect ViewportOf(PlayerInput pi)
        {
            var cam = pi ? pi.GetComponentInChildren<Camera>() : null;
            if (!cam && pi) { var hc = pi.GetComponent<HeroController>(); if (hc && hc.cameraTransform) cam = hc.cameraTransform.GetComponent<Camera>(); }
            return cam ? cam.rect : new Rect(0f, 0f, 1f, 1f);
        }

        void Show(Tip t, PlayerInput who)
        {
            _shownAt = Time.unscaledTime;
            bool pad = who && who.currentControlScheme == "Gamepad";
            foreach (Transform c in _keys) Destroy(c.gameObject);
            var keys = pad ? t.padKeys : t.keys;
            _keys.gameObject.SetActive(keys.Length > 0);
            float kw = 0f;
            foreach (var k in keys) kw += UiFactory.KeyBadge(_keys, _pal, k, 16).sizeDelta.x + 6f;
            if (!_keys.TryGetComponent(out LayoutElement kle)) kle = _keys.gameObject.AddComponent<LayoutElement>();   // (GetComponent ?? Add fails in the editor)
            kle.minWidth = kle.preferredWidth = Mathf.Max(0f, kw - 6f);                  // reserve the badges' room so the text never runs under them
            string text = t.text;
            if (pad) text = text.Replace("W / S to drive, A / D to steer, Space for the handbrake", "RT / LT to drive, left stick to steer, A for the handbrake").Replace("H for the horn", "Y for the horn")
                                .Replace("Get in with E.", "Get in with X.").Replace(" or W A S D", "").Replace("press E:", "press X:").Replace("on M.", "on View.");
            UiFactory.SetText(_text, text);
            UiAudio.Play(UiAudio.Toast);
        }

        void Build()
        {
            if (_canvas) Destroy(_canvas.gameObject);
            _pal = UiTheme.Current;
            _canvas = UiFactory.Canvas("TipsCanvas", 9, transform, false);          // under the HUD: a passing objective pin stays on top
            _card = UiFactory.Panel(_canvas.transform, "Tip", _pal, 14, 0.8f, _pal.Panel.A(0.9f), 0.5f);
            _card.pivot = new Vector2(0f, 0.5f);
            _card.sizeDelta = new Vector2(430f, 0f);
            var bar = UiFactory.Img(_card, "Accent", UiSprites.Rounded(3), _pal.Accent);
            bar.IgnoreLayout().rectTransform.anchorMin = new Vector2(0f, 0f);
            bar.rectTransform.anchorMax = new Vector2(0f, 1f);
            bar.rectTransform.pivot = new Vector2(0f, 0.5f);
            bar.rectTransform.offsetMin = new Vector2(8f, 12f); bar.rectTransform.offsetMax = new Vector2(12f, -12f);
            UiFactory.VLayout(_card.gameObject, 26, 18, 12, 14, 8f, TextAnchor.UpperLeft, true);
            var kick = UiFactory.Label(_card, "Kicker", UiFactory.Spaced("Tip"), 12, _pal.Accent, TextAnchor.MiddleLeft, UiTheme.Body, FontStyle.Bold);
            kick.horizontalOverflow = HorizontalWrapMode.Overflow;
            var row = UiFactory.Rect("Row", _card);
            UiFactory.HLayout(row.gameObject, 0, 0, 0, 0, 12f, TextAnchor.MiddleLeft);
            _keys = UiFactory.Rect("Keys", row);
            UiFactory.HLayout(_keys.gameObject, 0, 0, 0, 0, 6f, TextAnchor.MiddleLeft, true);
            _text = UiFactory.Label(row, "Text", "", 18, _pal.Text, TextAnchor.MiddleLeft, UiTheme.Body, FontStyle.Normal, true);
            _text.Layout(-1f, -1f, 1f);
            _group = _card.gameObject.AddComponent<CanvasGroup>();
            _group.alpha = 0f; _group.blocksRaycasts = false; _group.interactable = false;
        }
    }
}
