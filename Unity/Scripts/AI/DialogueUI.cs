using HeroesOfEgypt.Gameplay;
using HeroesOfEgypt.Players;
using HeroesOfEgypt.UI;
using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.InputSystem;
using UnityEngine.UI;
using Object = UnityEngine.Object;

namespace HeroesOfEgypt.AI
{
    /// <summary>
    /// The conversation panel: who you are talking to, what they said, quick things to say and a box to type anything.
    /// Typed messages go to the NPC's dialogue client (Claude through the game's server, or offline lines).
    /// Drawn with UGUI inside the talking hero's split-screen viewport, in the chapter's colours; Arabic lines are
    /// shaped and laid out right to left. Keyboard: type + Enter, Esc to leave. Gamepad: pick a quick reply, B to leave.
    /// Walking more than 5 m away also ends the conversation. Created automatically the first time it is needed.
    /// (The "[E] Talk to ... / Sit down" hint now lives in the HUD: HeroesOfEgypt.UI.GameHud.)
    /// </summary>
    public class DialogueUI : MonoBehaviour
    {
        static DialogueUI _instance;
        public static bool IsOpen => _instance != null && Alive(_instance._npc);

        static readonly Vector3[] Corners = new Vector3[4];

        /// <summary>Top edge of the open conversation panel in screen pixels (-1 when none is open), so the story's
        /// subtitles can sit above it instead of on top of it.</summary>
        public static float PanelTop
        {
            get
            {
                if (!IsOpen || _instance._panel == null || !_instance._panel.gameObject.activeInHierarchy) return -1f;
                _instance._panel.GetWorldCorners(Corners);
                return Corners[1].y;
            }
        }

        /// <summary>Story hooks: a conversation started / the player said something / the NPC answered / it ended.</summary>
        public static event Action<ITalkable, HeroController> Opened;
        public static event Action<ITalkable, string> PlayerSaid;
        public static event Action<ITalkable, string> NpcReplied;
        public static event Action<ITalkable> Closed;

        static bool Alive(ITalkable t) => t is Object o ? o != null : t != null;

        ITalkable _npc;
        HeroController _hero;
        string _line = "", _input = "";
        bool _waiting, _thanked;

        static readonly string[] QuickRamadan = { "Ramadan Kareem!", "Where's a good place for Iftar?", "Do you need any help?", "What's happening around here?" };
        static readonly string[] QuickEid = { "Eid Mubarak!", "Kol sana wenta tayeb!", "Do you need any help?", "What's happening around here?" };
        static readonly string[] QuickCampus = { "Ahlan! How are you?", "Do you need any help?", "What's happening on campus today?", "Where's the main hall?" };
        static readonly string[] QuickNormal = { "Ahlan! How are you?", "Do you need any help?", "What's happening around here?", "Where can I get good koshari?" };

        /// <summary>The ready-made replies when the person has none of their own: Ramadan greetings only in Ramadan (the
        /// graduation in June gets everyday ones).</summary>
        static string[] Quick
        {
            get
            {
                var s = Seasons.SeasonManager.Instance;
                if (s == null || s.IsRamadan) return QuickRamadan;
                if (s.IsEid) return QuickEid;
                return UiTheme.IsCampusChapter(Story.StoryProgress.Current) ? QuickCampus : QuickNormal;
            }
        }

        // ---------- UGUI ----------
        Canvas _canvas;
        UiPalette _pal;
        RectTransform _viewport, _panel, _quickRoot;
        CanvasGroup _group;
        GridLayoutGroup _grid;
        Text _name, _role, _lineText, _sayLabel, _footer, _initial;
        Image _avatar;
        InputField _field;
        Button _say, _bye;
        readonly List<Button> _quickButtons = new List<Button>();
        string[] _quickShown;
        string _lineShown;
        float _reveal;
        bool _gamepadHero;
        int _focusFrame = -1;

        static DialogueUI Get()
        {
            if (_instance == null) _instance = new GameObject("_DialogueUI").AddComponent<DialogueUI>();
            return _instance;
        }

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Boot() => Get();

        public static void Open(ITalkable npc, HeroController hero)
        {
            var ui = Get();
            if (Alive(ui._npc)) ui.Close();
            ui._npc = npc; ui._hero = hero; ui._input = ""; ui._thanked = false;
            hero.InputLocked = true;
            ui.ShowPanel();
            Opened?.Invoke(npc, hero);
            if (!string.IsNullOrEmpty(npc.OpeningLine)) { ui._line = npc.OpeningLine; return; }
            ui._line = "...";
            if (npc.Talk == null) { ui._line = "Ahlan! Ramadan Kareem."; return; }
            ui._waiting = true;
            npc.Talk.Say("(A young volunteer walks up and greets you. Greet them back in one short sentence.)", reply =>
            {
                if (!ReferenceEquals(ui._npc, npc)) return;
                ui._line = reply; ui._waiting = false;
                NpcReplied?.Invoke(npc, reply);
            });
        }

        /// <summary>Test / trailer aid: type a message into the open conversation one letter at a time (as a person would),
        /// then send it.</summary>
        public static void TypeAndSend(string msg, float charsPerSecond = 13f)
        {
            if (_instance == null || !Alive(_instance._npc) || string.IsNullOrEmpty(msg)) return;
            _instance.StartCoroutine(_instance.TypeRoutine(msg, charsPerSecond));
        }

        System.Collections.IEnumerator TypeRoutine(string msg, float cps)
        {
            for (int i = 1; i <= msg.Length; i++)
            {
                if (!Alive(_npc)) yield break;
                _input = msg.Substring(0, i);
                if (_field) _field.SetTextWithoutNotify(_input);
                yield return new WaitForSeconds(1f / Mathf.Max(1f, cps));
            }
            yield return new WaitForSeconds(0.4f);
            Send(msg);
        }

        /// <summary>End the current conversation from code (e.g. a cutscene), exactly as if the player pressed Esc.</summary>
        public static void CloseActive()
        {
            if (_instance != null && Alive(_instance._npc)) _instance.Close();
        }

        void Close()
        {
            if (_hero) _hero.InputLocked = false;
            var was = _npc;
            if (Alive(_npc)) _npc.EndTalk();
            _npc = null;
            if (Alive(was)) Closed?.Invoke(was); _hero = null; _waiting = false;
            HidePanel();
        }

        void Update()
        {
            if (!Alive(_npc))
            {
                if (_npc != null)
                {
                    // the person vanished mid-conversation: give the hero the controls back
                    _npc = null;
                    if (_hero) _hero.InputLocked = false;
                    _hero = null; _waiting = false;
                    HidePanel();
                }
                FadePanel(false);
                return;
            }
            if (_hero == null || Vector3.Distance(_hero.transform.position, _npc.transform.position) > 5f) { Close(); return; }
            _npc.FaceWhileTalking(_hero.transform.position);
            var face = _npc.transform.position - _hero.transform.position; face.y = 0f;
            if (face.sqrMagnitude > 0.01f)
                _hero.transform.rotation = Quaternion.Slerp(_hero.transform.rotation, Quaternion.LookRotation(face), 6f * Time.deltaTime);
            if (Keyboard.current != null && Keyboard.current.escapeKey.wasPressedThisFrame) { Close(); return; }
            if (GamepadBackPressed()) { Close(); return; }
            RefreshPanel();
        }

        bool GamepadBackPressed()
        {
            var pi = _hero ? _hero.GetComponent<PlayerInput>() : null;
            if (pi == null) return false;
            foreach (var d in pi.devices)
                if (d is Gamepad g && g.buttonEast.wasPressedThisFrame) return true;
            return false;
        }

        void Send(string msg)
        {
            if (_waiting || string.IsNullOrWhiteSpace(msg) || !Alive(_npc)) return;
            PlayerSaid?.Invoke(_npc, msg);
            if (_npc.Talk == null) { _line = "..."; return; }
            _waiting = true;
            _line = "...";
            var npc = _npc;
            npc.Talk.Say(msg, reply =>
            {
                if (!ReferenceEquals(_npc, npc)) return;
                _line = reply; _waiting = false;
                NpcReplied?.Invoke(npc, reply);
            });
            if (!_thanked && (msg.ToLower().Contains("help") || msg.ToLower().Contains("ramadan")))
            {
                HeroReputation.Add(1, "Kind words with " + npc.DisplayName, "Downtown");
                _thanked = true;
            }
            _input = "";
            if (_field) _field.SetTextWithoutNotify("");
            if (!_gamepadHero) _focusFrame = Time.frameCount + 1;
        }

        // ---------- panel ----------
        void BuildPanel()
        {
            if (_canvas) Destroy(_canvas.gameObject);
            _quickButtons.Clear(); _quickShown = null; _lineShown = null;
            _pal = UiTheme.Current;
            _canvas = UiFactory.Canvas("DialogueCanvas", 20, transform, true);
            _viewport = UiFactory.Rect("Viewport", _canvas.transform).Stretch();

            _panel = UiFactory.Panel(_viewport, "Dialogue", _pal, 22, 1f, _pal.Panel.A(0.95f), 0.75f);
            _panel.At(new Vector2(0.5f, 0f), new Vector2(0f, 24f), new Vector2(1000f, 0f), new Vector2(0.5f, 0f));
            _group = _panel.gameObject.AddComponent<CanvasGroup>();
            _group.alpha = 0f;
            UiFactory.Pattern(_panel, _pal.Accent.A(0.03f), 0.8f).rectTransform.Stretch(8f, 8f, 8f, 8f);
            UiFactory.VLayout(_panel.gameObject, 28, 28, 20, 16, 10f, TextAnchor.UpperLeft, true);

            // header: avatar, name, role
            var head = UiFactory.Rect("Header", _panel);
            UiFactory.HLayout(head.gameObject, 0, 0, 0, 0, 14f, TextAnchor.MiddleLeft);
            head.Layout(-1f, 58f);
            var av = UiFactory.Rect("Avatar", head);
            av.Layout(56f, 56f);
            UiFactory.Img(av, "Ring", UiSprites.CircleRing, _pal.Accent).rectTransform.Stretch();
            _avatar = UiFactory.Img(av, "Fill", UiSprites.Circle, _pal.Accent2);
            _avatar.rectTransform.Stretch(6f, 6f, 6f, 6f);
            _initial = UiFactory.Label(_avatar.rectTransform, "Initial", "", 26, Color.white, TextAnchor.MiddleCenter, UiTheme.Display, FontStyle.Bold, true);
            _initial.rectTransform.Stretch();
            var names = UiFactory.Rect("Names", head);
            UiFactory.VLayout(names.gameObject, 0, 0, 2, 0, 0f, TextAnchor.MiddleLeft);
            names.Layout(-1f, 56f, 1f);
            _name = UiFactory.Label(names, "Name", "", 26, _pal.Accent, TextAnchor.MiddleLeft, UiTheme.Body, FontStyle.Bold);
            _role = UiFactory.Label(names, "Role", "", 14, _pal.TextMuted, TextAnchor.MiddleLeft, UiTheme.Body, FontStyle.Bold);

            // what they said
            _lineText = UiFactory.Label(_panel, "Line", "", 25, _pal.Text, TextAnchor.UpperLeft, UiTheme.Body);
            _lineText.Layout(-1f, -1f, -1f, -1f, 84f);
            _lineText.lineSpacing = 1.1f;

            // quick replies (2 columns)
            _quickRoot = UiFactory.Rect("QuickReplies", _panel);
            _grid = _quickRoot.gameObject.AddComponent<GridLayoutGroup>();
            _grid.constraint = GridLayoutGroup.Constraint.FixedColumnCount; _grid.constraintCount = 2;
            _grid.spacing = new Vector2(10f, 8f); _grid.cellSize = new Vector2(467f, 42f);
            _grid.childAlignment = TextAnchor.UpperLeft;

            // input row
            var row = UiFactory.Rect("InputRow", _panel);
            UiFactory.HLayout(row.gameObject, 0, 0, 0, 0, 10f, TextAnchor.MiddleLeft);
            row.Layout(-1f, 52f);
            _field = UiFactory.Input(row, _pal, "Type anything... (Enter to send)", 200);
            _field.Layout(-1f, 52f, 1f);
            _field.onValueChanged.AddListener(v => _input = v);
            _field.onSubmit.AddListener(v => { Send(v); if (!_gamepadHero) _focusFrame = Time.frameCount + 1; });
            _say = UiFactory.Button(row, "Say", _pal, () => Send(_field.text));
            _say.Layout(120f, 52f);
            _sayLabel = _say.GetComponent<FancyButton>().label;
            _bye = UiFactory.Button(row, "Bye", _pal, () => { UiAudio.Play(UiAudio.Back); Close(); });
            _bye.Layout(110f, 52f);

            _footer = UiFactory.Label(_panel, "Footer", "", 14, _pal.TextMuted, TextAnchor.MiddleLeft);
        }

        void ShowPanel()
        {
            if (!_canvas || _pal != UiTheme.Current) BuildPanel();
            _canvas.gameObject.SetActive(true);
            var pi = _hero ? _hero.GetComponent<PlayerInput>() : null;
            _gamepadHero = pi != null && pi.currentControlScheme == "Gamepad";

            string display = _npc.DisplayName ?? "";
            UiFactory.SetText(_name, display);
            string role = _npc.Role ?? "";
            if (ArabicShaper.HasArabic(role)) UiFactory.SetText(_role, role); else UiFactory.SetText(_role, UiFactory.Spaced(role));
            _role.gameObject.SetActive(role.Length > 0);
            _initial.text = display.Length > 0 && !ArabicShaper.HasArabic(display.Substring(0, 1)) ? display.Substring(0, 1).ToUpperInvariant() : "";
            _avatar.color = Color.HSVToRGB(Mathf.Abs(display.GetHashCode() % 360) / 360f, 0.45f, 0.75f);
            _footer.text = _gamepadHero
                ? "Pick a reply with the D-pad / stick and A     ·     B or walk away to leave"
                : "Type anything and press Enter     ·     Esc or walk away to leave";
            _lineShown = null; _reveal = 0f;
            BuildQuickReplies();
            _focusFrame = Time.frameCount + 2;          // not this frame: the E that opened the panel must not be typed
            _group.alpha = Mathf.Max(_group.alpha, 0.01f);
        }

        void BuildQuickReplies()
        {
            var lines = (Alive(_npc) ? _npc.QuickLines : null) ?? Quick;
            if (_quickShown == lines) return;
            _quickShown = lines;
            foreach (var b in _quickButtons) if (b) Destroy(b.gameObject);
            _quickButtons.Clear();
            for (int i = 0; i < lines.Length && i < 6; i++)
            {
                string q = lines[i];
                var b = UiFactory.Button(_quickRoot, q, _pal, () => Send(q), ButtonStyle.Pill);
                _quickButtons.Add(b);
            }
            _quickRoot.gameObject.SetActive(_quickButtons.Count > 0);
        }

        void HidePanel()
        {
            if (EventSystem.current && _canvas && EventSystem.current.currentSelectedGameObject &&
                EventSystem.current.currentSelectedGameObject.transform.IsChildOf(_canvas.transform))
                EventSystem.current.SetSelectedGameObject(null);
            if (_field) { _field.DeactivateInputField(); _field.SetTextWithoutNotify(""); }
            _focusFrame = -1;
        }

        void FadePanel(bool show)
        {
            if (!_group) return;
            _group.alpha = Mathf.MoveTowards(_group.alpha, show ? 1f : 0f, Time.unscaledDeltaTime * 6f);
            _group.interactable = show; _group.blocksRaycasts = show;
            if (!show && _group.alpha <= 0f && _canvas && _canvas.gameObject.activeSelf) _canvas.gameObject.SetActive(false);
        }

        void RefreshPanel()
        {
            if (!_canvas) return;
            if (!_canvas.gameObject.activeSelf) _canvas.gameObject.SetActive(true);
            FadePanel(true);

            // sit inside the talking hero's viewport (split-screen)
            Camera cam = _hero.cameraTransform ? _hero.cameraTransform.GetComponent<Camera>() : null;
            if (!cam) cam = _hero.GetComponentInChildren<Camera>();
            Rect r = cam ? cam.rect : new Rect(0f, 0f, 1f, 1f);
            _viewport.anchorMin = r.min; _viewport.anchorMax = r.max;
            _viewport.offsetMin = _viewport.offsetMax = Vector2.zero;
            float w = Mathf.Min(1000f, _viewport.rect.width - 48f);
            if (w > 100f && Mathf.Abs(_panel.sizeDelta.x - w) > 0.5f) _panel.sizeDelta = new Vector2(w, _panel.sizeDelta.y);
            _grid.cellSize = new Vector2(Mathf.Max(100f, (_panel.sizeDelta.x - 56f - _grid.spacing.x) / 2f), 42f);

            // the line, typed out (Arabic is shown at once: letters must be shaped as whole words)
            if (_lineShown != _line) { _lineShown = _line; _reveal = 0f; }
            string text;
            if (_waiting && (_line == "..." || string.IsNullOrEmpty(_line)))
                text = new string('•', 1 + (int)(Time.unscaledTime * 3f) % 3);
            else if (ArabicShaper.HasArabic(_line)) text = _line;
            else
            {
                _reveal += Time.unscaledDeltaTime * 75f;
                text = _line.Substring(0, Mathf.Min(_line.Length, Mathf.FloorToInt(_reveal)));
            }
            UiFactory.SetText(_lineText, text);
            _sayLabel.text = _waiting ? "..." : "Say";
            BuildQuickReplies();

            // focus: the text box for keyboard players, the first quick reply for gamepad players
            var es = EventSystem.current;
            if (es && _focusFrame >= 0 && Time.frameCount >= _focusFrame)
            {
                _focusFrame = -1;
                if (_gamepadHero && _quickButtons.Count > 0) UiFactory.Select(_quickButtons[0]);
                else { es.SetSelectedGameObject(_field.gameObject); _field.ActivateInputField(); }
            }
            else if (es && _focusFrame < 0)
            {
                var sel = es.currentSelectedGameObject;
                if (!sel || !sel.transform.IsChildOf(_canvas.transform)) _focusFrame = Time.frameCount;
            }
        }
    }
}
