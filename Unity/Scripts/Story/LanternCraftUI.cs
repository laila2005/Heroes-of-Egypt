using System;
using UnityEngine;
using UnityEngine.InputSystem;

namespace HeroesOfEgypt.Story
{
    /// <summary>
    /// The fanous-making mini-game at Amm Hassan's bench (Lantern Workshop): 1) choose the shape, 2) set a coloured glass
    /// panel in each side of the tin frame, 3) solder the joints with the hot iron (press when the iron is on the joint),
    /// 4) light the candle. Keyboard (arrows/WASD + Enter/Space/E, Esc to step away), gamepad (d-pad/stick + A, B to step
    /// away) or mouse. Both players can play on the same panel. Never fails: a missed joint is simply tried again.
    /// </summary>
    public class LanternCraftUI : MonoBehaviour
    {
        public static readonly string[] Shapes = { "Abu Welad", "Farouk", "Nigma" };
        public static readonly string[] ShapeInfo =
        {
            "'Father of kids': a six-sided fanous with little lanterns all around it.",
            "The big royal one, tall with a crown - named after King Farouk.",
            "The star: pointed glass all around, it throws stars on the walls.",
        };
        public static readonly string[] GlassNames = { "Red", "Green", "Blue", "Amber", "Clear", "Purple" };
        public static readonly Color[] GlassColors =
        {
            new Color(0.92f, 0.12f, 0.10f), new Color(0.10f, 0.68f, 0.25f), new Color(0.15f, 0.35f, 0.95f),
            new Color(1.00f, 0.62f, 0.10f), new Color(0.92f, 0.95f, 0.95f), new Color(0.62f, 0.22f, 0.85f),
        };
        public const int Panels = 6, Joints = 4;

        public sealed class Result
        {
            public int shape;
            public int[] glass = new int[Panels];
            public int misses;
        }

        /// <summary>0 shape, 1 glass, 2 solder, 3 light, 4 finished.</summary>
        public static event Action<int> StageChanged;
        /// <summary>A joint was soldered (true) or missed (false).</summary>
        public static event Action<bool> Soldered;

        static LanternCraftUI _i;
        public static bool IsOpen => _i != null && _i._open;

        bool _open;
        int _stage, _sel, _panel, _joint;
        float _marker, _dir = 1f, _zone, _openedAt, _nextNav, _flash;
        string _flashText = "";
        Result _r;
        Action<Result> _done;
        Action _cancel;
        GUIStyle _title, _text, _small, _btn;

        public static void Open(Action<Result> onDone, Action onStepAway = null)
        {
            if (_i == null) { var go = new GameObject("_LanternCraftUI"); DontDestroyOnLoad(go); _i = go.AddComponent<LanternCraftUI>(); }
            _i._r = new Result();
            for (int k = 0; k < Panels; k++) _i._r.glass[k] = -1;
            _i._done = onDone; _i._cancel = onStepAway;
            _i._open = true; _i._openedAt = Time.unscaledTime;
            _i.SetStage(0);
            StoryHeroes.LockAll(true);
        }

        /// <summary>Close without finishing or calling back (the chapter was restarted).</summary>
        public static void Cancel()
        {
            if (_i == null || !_i._open) return;
            _i._open = false; _i._done = null; _i._cancel = null;
            StoryHeroes.LockAll(false);
        }

        void SetStage(int s)
        {
            _stage = s; _sel = 0; _panel = 0; _joint = 0; _marker = 0f; _dir = 1f;
            _zone = UnityEngine.Random.Range(0.25f, 0.75f);
            StageChanged?.Invoke(s);
        }

        void Close(bool finished)
        {
            _open = false;
            StoryHeroes.LockAll(false);
            if (finished) { var cb = _done; _done = null; cb?.Invoke(_r); }
            else { var cb = _cancel; _cancel = null; cb?.Invoke(); }
        }

        void Update()
        {
            if (!_open) return;
            if (_stage == 2)
            {
                // the soldering iron sweeps along the seam
                _marker += _dir * Time.unscaledDeltaTime * (0.7f + 0.12f * _joint);
                if (_marker > 1f) { _marker = 1f; _dir = -1f; }
                if (_marker < 0f) { _marker = 0f; _dir = 1f; }
            }
            if (_flash > 0f) _flash -= Time.unscaledDeltaTime;
            if (Time.unscaledTime - _openedAt < 0.35f) return;

            int nx = 0, ny = 0; bool ok = false, back = false;
            var kb = Keyboard.current;
            if (kb != null)
            {
                if (kb.leftArrowKey.wasPressedThisFrame || kb.aKey.wasPressedThisFrame) nx = -1;
                if (kb.rightArrowKey.wasPressedThisFrame || kb.dKey.wasPressedThisFrame) nx = 1;
                if (kb.upArrowKey.wasPressedThisFrame || kb.wKey.wasPressedThisFrame) ny = -1;
                if (kb.downArrowKey.wasPressedThisFrame || kb.sKey.wasPressedThisFrame) ny = 1;
                if (kb.enterKey.wasPressedThisFrame || kb.numpadEnterKey.wasPressedThisFrame || kb.spaceKey.wasPressedThisFrame || kb.eKey.wasPressedThisFrame) ok = true;
                if (kb.escapeKey.wasPressedThisFrame || kb.backspaceKey.wasPressedThisFrame) back = true;
            }
            foreach (var pad in Gamepad.all)
            {
                var st = pad.leftStick.ReadValue();
                if (pad.dpad.left.wasPressedThisFrame) nx = -1;
                if (pad.dpad.right.wasPressedThisFrame) nx = 1;
                if (pad.dpad.up.wasPressedThisFrame) ny = -1;
                if (pad.dpad.down.wasPressedThisFrame) ny = 1;
                if (st.magnitude > 0.6f && Time.unscaledTime > _nextNav)
                {
                    if (Mathf.Abs(st.x) > Mathf.Abs(st.y)) nx = st.x > 0 ? 1 : -1; else ny = st.y > 0 ? -1 : 1;
                    _nextNav = Time.unscaledTime + 0.25f;
                }
                if (pad.buttonSouth.wasPressedThisFrame || pad.buttonWest.wasPressedThisFrame) ok = true;
                if (pad.buttonEast.wasPressedThisFrame) back = true;
            }
            if (back) { Close(false); return; }
            Handle(nx, ny, ok);
        }

        void Handle(int nx, int ny, bool ok)
        {
            switch (_stage)
            {
                case 0:
                    if (nx != 0 || ny != 0) _sel = (_sel + (nx != 0 ? nx : ny) + Shapes.Length) % Shapes.Length;
                    if (ok) PickShape(_sel);
                    break;
                case 1:
                    if (nx != 0) _panel = (_panel + nx + Panels) % Panels;
                    if (ny != 0) _sel = (_sel + ny + GlassNames.Length) % GlassNames.Length;
                    if (ok) SetGlass(_panel, _sel);
                    break;
                case 2:
                    if (ok) Solder();
                    break;
                case 3:
                    if (ok) { SetStage(4); }
                    break;
                case 4:
                    if (ok) Close(true);
                    break;
            }
        }

        void PickShape(int s) { _r.shape = s; SetStage(1); }

        void SetGlass(int panel, int colour)
        {
            _r.glass[panel] = colour;
            // next empty panel, keeping the colour cursor where it is
            for (int k = 1; k <= Panels; k++)
            {
                int p = (panel + k) % Panels;
                if (_r.glass[p] < 0) { _panel = p; return; }
            }
            SetStage(2);
        }

        void Solder()
        {
            bool hit = Mathf.Abs(_marker - _zone) <= 0.09f + 0.02f;
            Soldered?.Invoke(hit);
            if (hit)
            {
                _joint++;
                _flashText = "Tsssss! A clean joint."; _flash = 1.2f;
                _zone = UnityEngine.Random.Range(0.15f, 0.85f);
                if (_joint >= Joints) { int j = _joint; SetStage(3); _joint = j; }
            }
            else
            {
                _r.misses++;
                _flashText = "Too early or too late - the tin cooled. Again!"; _flash = 1.2f;
            }
        }

        // ---------------- drawing ----------------

        void Styles()
        {
            if (_title != null) return;
            _title = new GUIStyle(GUI.skin.label) { fontSize = 22, fontStyle = FontStyle.Bold, normal = { textColor = new Color(1f, 0.82f, 0.4f) } };
            _text = new GUIStyle(GUI.skin.label) { fontSize = 16, wordWrap = true, normal = { textColor = Color.white } };
            _small = new GUIStyle(GUI.skin.label) { fontSize = 13, wordWrap = true, normal = { textColor = new Color(0.85f, 0.85f, 0.85f) } };
            _btn = new GUIStyle(GUI.skin.button) { fontSize = 16 };
        }

        static void Fill(Rect r, Color c)
        {
            var old = GUI.color; GUI.color = c; GUI.DrawTexture(r, Texture2D.whiteTexture); GUI.color = old;
        }

        void OnGUI()
        {
            if (!_open) return;
            GUI.depth = -10;
            Styles();
            float w = Mathf.Min(860f, Screen.width - 40f), h = Mathf.Min(470f, Screen.height - 40f);
            var r = new Rect((Screen.width - w) / 2f, (Screen.height - h) / 2f, w, h);
            Fill(r, new Color(0.05f, 0.04f, 0.03f, 0.92f));
            var preview = new Rect(r.x + 20, r.y + 50, 300, h - 90);
            DrawLantern(preview);
            GUI.Label(new Rect(r.x + 20, r.y + 12, w - 40, 32), "Amm Hassan's bench - Taht el-Rab', Bab Zuweila", _title);

            var right = new Rect(r.x + 340, r.y + 56, w - 360, h - 100);
            GUILayout.BeginArea(right);
            switch (_stage)
            {
                case 0:
                    GUILayout.Label("1/4  Choose the shape", _title);
                    GUILayout.Label("Amm Hassan: \"Every fanous starts as a flat sheet of tin. First, what shape?\"", _text);
                    GUILayout.Space(6);
                    for (int i = 0; i < Shapes.Length; i++)
                    {
                        if (GUILayout.Button((i == _sel ? "> " : "") + Shapes[i], _btn, GUILayout.Height(34))) { PickShape(i); break; }
                        GUILayout.Label(ShapeInfo[i], _small);
                    }
                    break;
                case 1:
                    GUILayout.Label($"2/4  Coloured glass - panel {_panel + 1} of {Panels}", _title);
                    GUILayout.Label("Left/right: choose the panel.  Up/down: choose the glass.  Confirm: set it in the frame.", _small);
                    GUILayout.Label("Amm Hassan: \"Mix your colours - red next to green, blue next to amber - and the light will dance.\"", _text);
                    GUILayout.Space(6);
                    for (int i = 0; i < GlassNames.Length; i++)
                    {
                        GUILayout.BeginHorizontal();
                        var sw = GUILayoutUtility.GetRect(26, 26, GUILayout.Width(26));
                        Fill(sw, GlassColors[i]);
                        if (GUILayout.Button((i == _sel ? "> " : "") + GlassNames[i] + " glass", _btn, GUILayout.Height(28))) { _sel = i; SetGlass(_panel, i); }
                        GUILayout.EndHorizontal();
                        if (_stage != 1) break;
                    }
                    break;
                case 2:
                    GUILayout.Label($"3/4  Solder the joints - {_joint}/{Joints}", _title);
                    GUILayout.Label("Press confirm when the hot iron is on the joint (the gold mark). Amm Hassan: \"Not too fast... the tin must melt, not burn.\"", _text);
                    GUILayout.Space(14);
                    var bar = GUILayoutUtility.GetRect(right.width, 34);
                    Fill(bar, new Color(0.35f, 0.35f, 0.37f));
                    var zone = new Rect(bar.x + bar.width * (_zone - 0.09f), bar.y, bar.width * 0.18f, bar.height);
                    Fill(zone, new Color(1f, 0.78f, 0.25f, 0.9f));
                    Fill(new Rect(bar.x + bar.width * _marker - 4, bar.y - 8, 8, bar.height + 16), new Color(1f, 0.35f, 0.1f));
                    GUILayout.Space(10);
                    if (GUILayout.Button("Solder!", _btn, GUILayout.Height(36))) Solder();
                    break;
                case 3:
                    GUILayout.Label("4/4  Light it", _title);
                    GUILayout.Label("A candle inside, like the old days (today many use a small bulb). Confirm to light your fanous.", _text);
                    GUILayout.Space(10);
                    if (GUILayout.Button("Light the candle", _btn, GUILayout.Height(40))) SetStage(4);
                    break;
                case 4:
                    GUILayout.Label("Mashallah - your fanous is finished!", _title);
                    GUILayout.Label($"A {Shapes[_r.shape]} fanous with {Describe(_r.glass)} glass. Amm Hassan: \"Tin, glass, fire and patience. " +
                                    "This one will shine for fifty Ramadans.\"", _text);
                    GUILayout.Space(10);
                    if (GUILayout.Button("Take it (a gift for Salma)", _btn, GUILayout.Height(40))) { GUILayout.EndArea(); Close(true); return; }
                    break;
            }
            if (_flash > 0f) { GUILayout.Space(8); GUILayout.Label(_flashText, _title); }
            GUILayout.EndArea();
            GUI.Label(new Rect(r.x + 20, r.yMax - 32, w - 40, 24), "Keyboard: arrows + Enter (Esc to step away)   Gamepad: d-pad + A (B to step away)", _small);
        }

        void DrawLantern(Rect area)
        {
            bool lit = _stage >= 4;
            float cx = area.center.x, top = area.y + 30, bodyH = _r.shape == 1 ? 170f : 130f, bodyW = _r.shape == 1 ? 150f : 130f;
            var tin = new Color(0.32f, 0.30f, 0.27f);
            if (lit) Fill(new Rect(cx - bodyW, top + 10, bodyW * 2f, bodyH + 120), new Color(1f, 0.75f, 0.3f, 0.12f));
            // hanging ring and roof
            Fill(new Rect(cx - 6, top - 22, 12, 22), tin);
            for (int k = 0; k < 6; k++)
            {
                float rw = 20 + k * (bodyW - 20) / 6f;
                Fill(new Rect(cx - rw / 2f, top + k * 9, rw, 9), tin);
            }
            if (_r.shape == 1) Fill(new Rect(cx - 20, top - 34, 40, 12), new Color(0.75f, 0.58f, 0.2f));    // Farouk's crown
            float by = top + 54;
            // the glass panels, side by side as the eye sees them around the frame
            float pw = bodyW / Panels;
            for (int p = 0; p < Panels; p++)
            {
                var pr = new Rect(cx - bodyW / 2f + p * pw + 2, by, pw - 4, bodyH);
                int g = _r.glass[p];
                Color c = g >= 0 ? GlassColors[g] : new Color(0.12f, 0.12f, 0.12f);
                if (g >= 0) c.a = lit ? 1f : 0.75f;
                Fill(pr, c);
                if (_stage == 1 && p == _panel) Fill(new Rect(pr.x, pr.yMax + 4, pr.width, 5), new Color(1f, 0.85f, 0.3f));
                if (_r.shape == 2) Fill(new Rect(pr.x + pr.width / 2f - 3, by - 14, 6, 14), c);                 // star points
            }
            for (int p = 0; p <= Panels; p++) Fill(new Rect(cx - bodyW / 2f + p * pw - 2, by - 2, 4, bodyH + 4), tin);
            // solder joints
            for (int j = 0; j < Joints; j++)
            {
                var jr = new Rect(cx - bodyW / 2f - 10 + j * (bodyW + 20) / (Joints - 1) - 5, by + bodyH + 6, 10, 10);
                Fill(jr, _stage > 2 || j < _joint ? new Color(0.8f, 0.8f, 0.82f) : new Color(0.2f, 0.2f, 0.2f));
            }
            // base
            Fill(new Rect(cx - bodyW / 2f - 8, by + bodyH + 18, bodyW + 16, 12), tin);
            Fill(new Rect(cx - bodyW / 3f, by + bodyH + 30, bodyW * 2f / 3f, 10), tin);
            if (_r.shape == 0)
            {
                // the little "kids" around Abu Welad
                foreach (float sx in new[] { -1f, 1f })
                    for (int k = 0; k < 2; k++)
                    {
                        var kr = new Rect(cx + sx * (bodyW / 2f + 18) - 11, by + 20 + k * 60, 22, 34);
                        int g = _r.glass[(k * 3 + (sx > 0 ? 1 : 0)) % Panels];
                        Fill(kr, g >= 0 ? GlassColors[g] : new Color(0.12f, 0.12f, 0.12f));
                        Fill(new Rect(kr.x - 2, kr.y - 6, kr.width + 4, 6), tin);
                    }
            }
            if (lit) Fill(new Rect(cx - 6, by + bodyH / 2f - 12, 12, 24), new Color(1f, 0.9f, 0.5f));
        }

        public static string Describe(int[] glass)
        {
            if (glass == null || glass.Length == 0) return "coloured";
            var used = new System.Collections.Generic.List<string>();
            foreach (var g in glass)
                if (g >= 0 && g < GlassNames.Length && !used.Contains(GlassNames[g].ToLowerInvariant())) used.Add(GlassNames[g].ToLowerInvariant());
            if (used.Count == 0) return "coloured";
            if (used.Count == 1) return used[0];
            return string.Join(", ", used.GetRange(0, used.Count - 1)) + " and " + used[used.Count - 1];
        }
    }
}
