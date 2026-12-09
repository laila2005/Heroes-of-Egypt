using System;
using UnityEngine;
using UnityEngine.InputSystem;

namespace HeroesOfEgypt.Story
{
    /// <summary>
    /// A small "choose one" panel for story moments (which garland for the hara, what goes back on Tant Mona's plate).
    /// Keyboard: arrows / W S, Enter / Space / E, or number keys. Gamepad: d-pad / left stick and A. Mouse: click.
    /// Heroes' controls are locked while it is open. Created automatically.
    /// </summary>
    public class StoryChoiceUI : MonoBehaviour
    {
        static StoryChoiceUI _i;

        string _title, _prompt;
        string[] _options;
        Action<int> _done;
        int _sel;
        float _openedAt, _nextNav;
        GUIStyle _titleStyle, _textStyle, _btn, _btnSel;

        public static bool IsOpen => _i != null && _i._options != null;

        public static void Show(string title, string prompt, string[] options, Action<int> onChosen)
        {
            if (options == null || options.Length == 0) { onChosen?.Invoke(0); return; }
            if (_i == null) { var go = new GameObject("_StoryChoiceUI"); DontDestroyOnLoad(go); _i = go.AddComponent<StoryChoiceUI>(); }
            _i._title = title; _i._prompt = prompt; _i._options = options; _i._done = onChosen;
            _i._sel = 0; _i._openedAt = Time.unscaledTime; _i._nextNav = 0f;
            StoryHeroes.LockAll(true);
        }

        /// <summary>Close without choosing (the chapter was restarted).</summary>
        public static void Cancel()
        {
            if (_i == null || _i._options == null) return;
            _i._options = null; _i._done = null;
            StoryHeroes.LockAll(false);
        }

        void Choose(int i)
        {
            if (_options == null) return;
            var cb = _done;
            _options = null; _done = null;
            StoryHeroes.LockAll(false);
            cb?.Invoke(Mathf.Clamp(i, 0, 99));
        }

        void Update()
        {
            if (_options == null) return;
            if (Time.unscaledTime - _openedAt < 0.3f) return;      // the key that opened the panel must not choose
            int nav = 0; bool ok = false;
            var kb = Keyboard.current;
            if (kb != null)
            {
                if (kb.upArrowKey.wasPressedThisFrame || kb.wKey.wasPressedThisFrame || kb.leftArrowKey.wasPressedThisFrame) nav = -1;
                if (kb.downArrowKey.wasPressedThisFrame || kb.sKey.wasPressedThisFrame || kb.rightArrowKey.wasPressedThisFrame) nav = 1;
                if (kb.enterKey.wasPressedThisFrame || kb.numpadEnterKey.wasPressedThisFrame || kb.spaceKey.wasPressedThisFrame || kb.eKey.wasPressedThisFrame) ok = true;
                for (int i = 0; i < Mathf.Min(9, _options.Length); i++)
                    if (kb[(Key)((int)Key.Digit1 + i)].wasPressedThisFrame) { Choose(i); return; }
            }
            foreach (var pad in Gamepad.all)
            {
                float y = pad.leftStick.ReadValue().y;
                if (pad.dpad.up.wasPressedThisFrame || pad.dpad.left.wasPressedThisFrame) nav = -1;
                if (pad.dpad.down.wasPressedThisFrame || pad.dpad.right.wasPressedThisFrame) nav = 1;
                if (Mathf.Abs(y) > 0.6f && Time.unscaledTime > _nextNav) { nav = y > 0 ? -1 : 1; _nextNav = Time.unscaledTime + 0.25f; }
                if (pad.buttonSouth.wasPressedThisFrame || pad.buttonWest.wasPressedThisFrame) ok = true;
            }
            if (nav != 0) _sel = (_sel + nav + _options.Length) % _options.Length;
            if (ok) Choose(_sel);
        }

        void OnGUI()
        {
            if (_options == null) return;
            GUI.depth = -10;
            if (_titleStyle == null)
            {
                _titleStyle = new GUIStyle(GUI.skin.label) { fontSize = 22, fontStyle = FontStyle.Bold, wordWrap = true, normal = { textColor = new Color(1f, 0.82f, 0.4f) } };
                _textStyle = new GUIStyle(GUI.skin.label) { fontSize = 17, wordWrap = true, normal = { textColor = Color.white } };
                _btn = new GUIStyle(GUI.skin.button) { fontSize = 18, alignment = TextAnchor.MiddleLeft, padding = new RectOffset(16, 12, 6, 6) };
                _btnSel = new GUIStyle(_btn) { fontStyle = FontStyle.Bold };
                _btnSel.normal.textColor = _btnSel.hover.textColor = new Color(1f, 0.85f, 0.35f);
            }
            float w = Mathf.Min(620f, Screen.width - 40f), h = 120f + _options.Length * 46f;
            var r = new Rect((Screen.width - w) / 2f, (Screen.height - h) / 2f, w, h);
            GUI.color = new Color(0f, 0f, 0f, 0.85f);
            GUI.Box(r, GUIContent.none);
            GUI.color = Color.white;
            GUILayout.BeginArea(new Rect(r.x + 20, r.y + 14, r.width - 40, r.height - 24));
            GUILayout.Label(_title, _titleStyle);
            if (!string.IsNullOrEmpty(_prompt)) GUILayout.Label(_prompt, _textStyle);
            GUILayout.Space(8);
            for (int i = 0; i < _options.Length; i++)
            {
                if (GUILayout.Button($"{(i == _sel ? "> " : "   ")}{i + 1}. {_options[i]}", i == _sel ? _btnSel : _btn, GUILayout.Height(38)))
                { Choose(i); GUILayout.EndArea(); return; }
            }
            GUILayout.EndArea();
        }
    }
}
