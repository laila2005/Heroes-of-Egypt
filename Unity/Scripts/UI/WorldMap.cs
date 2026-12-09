using System.Collections.Generic;
using System.Linq;
using HeroesOfEgypt.Gameplay;
using HeroesOfEgypt.Missions;
using HeroesOfEgypt.Players;
using HeroesOfEgypt.Story;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using UnityEngine.UI;

namespace HeroesOfEgypt.UI
{
    /// <summary>
    /// The full map (M on the keyboard, Select / View on a gamepad): the real city seen straight from above, live, with the
    /// game paused. Markers: both heroes (with the way they face), the current objective, someone asking for help, photo
    /// stands, bus stops, helipads, the airport and the district names (MapLabel components placed by the scene builder).
    /// Zoom with the mouse wheel / triggers (from a street to the whole Cairo - SUTech region), pan by dragging, with WASD or
    /// the left stick; C / right-stick click centres on the hero; M, Esc or B closes.
    /// </summary>
    public class WorldMap : MonoBehaviour
    {
        public const int SkyLayer = 30;              // the cloud dome and rain/dust: not drawn on the map
        public static bool IsOpen { get; private set; }

        Canvas _canvas;
        RectTransform _root, _mapRect, _markers;
        RawImage _image;
        CanvasGroup _group;
        Text _title, _scale;
        UiPalette _pal;
        Camera _cam;
        RenderTexture _rt;
        Vector3 _centre;
        float _size = 600f, _sizeGoal = 600f;
        float _prevTimeScale = 1f;
        bool _dragging; Vector2 _lastMouse;

        const float MinSize = 60f, MaxSize = 30000f;

        class Marker { public RectTransform rt; public Image icon; public Text label; public System.Func<Vector3?> where; public System.Func<float> yaw; public bool always; }
        readonly List<Marker> _list = new List<Marker>();

        void Start() => Build();

        void OnDestroy()
        {
            if (IsOpen) Close();
            if (_rt) { _rt.Release(); Destroy(_rt); }
        }

        // ---------- input ----------

        void Update()
        {
            var kb = Keyboard.current;
            var pad = Gamepad.current;
            bool toggle = (kb != null && kb.mKey.wasPressedThisFrame) || (pad != null && pad.selectButton.wasPressedThisFrame);
            bool back = (kb != null && kb.escapeKey.wasPressedThisFrame) || (pad != null && pad.buttonEast.wasPressedThisFrame);
            if (!IsOpen)
            {
                if (toggle && CanOpen()) Open();
                return;
            }
            if (toggle || back) { Close(); return; }
            Navigate(kb, pad);
            Draw();
        }

        static bool CanOpen() => !PauseMenu.IsPaused && !AI.DialogueUI.IsOpen && !UiServices.LoadingVisible && StoryHeroes.All().Count > 0;

        void Navigate(Keyboard kb, Gamepad pad)
        {
            float dt = Time.unscaledDeltaTime;
            Vector2 move = Vector2.zero;
            if (kb != null)
            {
                if (kb.wKey.isPressed || kb.upArrowKey.isPressed) move.y += 1f;
                if (kb.sKey.isPressed || kb.downArrowKey.isPressed) move.y -= 1f;
                if (kb.dKey.isPressed || kb.rightArrowKey.isPressed) move.x += 1f;
                if (kb.aKey.isPressed || kb.leftArrowKey.isPressed) move.x -= 1f;
                if (kb.eKey.isPressed || kb.equalsKey.isPressed) _sizeGoal *= Mathf.Pow(0.35f, dt);
                if (kb.qKey.isPressed || kb.minusKey.isPressed) _sizeGoal /= Mathf.Pow(0.35f, dt);
                if (kb.cKey.wasPressedThisFrame) CentreOnHero();
            }
            if (pad != null)
            {
                move += pad.leftStick.ReadValue();
                float zoom = pad.rightTrigger.ReadValue() - pad.leftTrigger.ReadValue();
                if (Mathf.Abs(zoom) > 0.05f) _sizeGoal *= Mathf.Pow(0.3f, zoom * dt);
                if (pad.rightStickButton.wasPressedThisFrame) CentreOnHero();
            }
            var mouse = Mouse.current;
            if (mouse != null)
            {
                float wheel = mouse.scroll.ReadValue().y;
                if (Mathf.Abs(wheel) > 0.01f)
                {
                    // zoom towards the cursor
                    var before = ScreenToWorld(mouse.position.ReadValue());
                    _sizeGoal *= wheel > 0f ? 0.8f : 1.25f;
                    _sizeGoal = Mathf.Clamp(_sizeGoal, MinSize, MaxSize);
                    float k = 1f - _sizeGoal / Mathf.Max(1f, _size);
                    if (before.HasValue) _centre += (before.Value - _centre) * k;
                }
                bool down = mouse.leftButton.isPressed || mouse.rightButton.isPressed;
                var mp = mouse.position.ReadValue();
                if (down && _dragging)
                {
                    var d = mp - _lastMouse;
                    float metresPerPixel = _size * 2f / Mathf.Max(1f, Screen.height);
                    _centre -= new Vector3(d.x, 0f, d.y) * metresPerPixel;
                }
                _dragging = down; _lastMouse = mp;
            }
            _sizeGoal = Mathf.Clamp(_sizeGoal, MinSize, MaxSize);
            _size = Mathf.Lerp(_size, _sizeGoal, 1f - Mathf.Exp(-12f * dt));
            if (move.sqrMagnitude > 0.01f) _centre += new Vector3(move.x, 0f, move.y) * _size * 1.1f * dt;
            if (_cam)
            {
                _cam.orthographicSize = _size;
                _cam.transform.position = new Vector3(_centre.x, 3000f, _centre.z);
                _cam.aspect = Mathf.Max(0.5f, Screen.width / (float)Mathf.Max(1, Screen.height));
            }
            _scale.text = _size >= 1000f ? $"{_size * 2f / 1000f:0.#} km across" : $"{Mathf.RoundToInt(_size * 2f)} m across";
        }

        Vector3? ScreenToWorld(Vector2 screen)
        {
            if (!_cam) return null;
            var vp = new Vector3(screen.x / Mathf.Max(1, Screen.width), screen.y / Mathf.Max(1, Screen.height), 0f);
            var p = _cam.ViewportToWorldPoint(vp);
            return new Vector3(p.x, 0f, p.z);
        }

        void CentreOnHero()
        {
            var h = StoryHeroes.Zain ?? StoryHeroes.All().FirstOrDefault();
            if (h) _centre = h.transform.position;
        }

        // ---------- open / close ----------

        void Open()
        {
            IsOpen = true;
            _prevTimeScale = Time.timeScale;
            Time.timeScale = 0f;
            CentreOnHero();
            _size = _sizeGoal = 600f;
            int w = Mathf.Clamp(Screen.width, 640, 1920), h = Mathf.Clamp(Screen.height, 360, 1080);
            if (!_rt || _rt.width != w || _rt.height != h)
            {
                if (_rt) { _rt.Release(); Destroy(_rt); }
                _rt = new RenderTexture(w, h, 24, RenderTextureFormat.ARGB32) { name = "WorldMap" };
            }
            var go = new GameObject("_MapCamera");
            _cam = go.AddComponent<Camera>();
            _cam.orthographic = true;
            _cam.transform.rotation = Quaternion.Euler(90f, 0f, 0f);           // north up
            _cam.nearClipPlane = 10f; _cam.farClipPlane = 4000f;
            _cam.clearFlags = CameraClearFlags.SolidColor;
            _cam.backgroundColor = new Color(0.66f, 0.6f, 0.5f);                 // the desert beyond the map
            _cam.cullingMask = ~((1 << SkyLayer) | (1 << 5));
            _cam.targetTexture = _rt;
            var data = go.AddComponent<UniversalAdditionalCameraData>();
            data.renderShadows = false; data.renderPostProcessing = false;
            _image.texture = _rt;
            RenderPipelineManager.beginCameraRendering += OnBeginCamera;
            RenderPipelineManager.endCameraRendering += OnEndCamera;
            CollectMarkers();
            _group.alpha = 1f;
            _group.blocksRaycasts = true;
            UiAudio.Play(UiAudio.Select);
            Navigate(null, null);
        }

        void Close()
        {
            IsOpen = false;
            Time.timeScale = _prevTimeScale <= 0f ? 1f : _prevTimeScale;
            RenderPipelineManager.beginCameraRendering -= OnBeginCamera;
            RenderPipelineManager.endCameraRendering -= OnEndCamera;
            if (_cam) Destroy(_cam.gameObject);
            _cam = null;
            if (_group) { _group.alpha = 0f; _group.blocksRaycasts = false; }
            UiAudio.Play(UiAudio.Back);
        }

        // a clear midday look for the map whatever the time and weather: no fog, even light
        bool _fog; AmbientMode _ambMode; Color _amb; float _sunI; Quaternion _sunRot; Light _sun;

        void OnBeginCamera(ScriptableRenderContext ctx, Camera cam)
        {
            if (cam != _cam) return;
            _fog = RenderSettings.fog; _ambMode = RenderSettings.ambientMode; _amb = RenderSettings.ambientLight;
            RenderSettings.fog = false;
            RenderSettings.ambientMode = AmbientMode.Flat;
            RenderSettings.ambientLight = new Color(0.62f, 0.6f, 0.56f);
            _sun = RenderSettings.sun;
            if (_sun) { _sunI = _sun.intensity; _sunRot = _sun.transform.rotation; _sun.intensity = 1.1f; _sun.transform.rotation = Quaternion.Euler(60f, 160f, 0f); }
        }

        void OnEndCamera(ScriptableRenderContext ctx, Camera cam)
        {
            if (cam != _cam) return;
            RenderSettings.fog = _fog; RenderSettings.ambientMode = _ambMode; RenderSettings.ambientLight = _amb;
            if (_sun) { _sun.intensity = _sunI; _sun.transform.rotation = _sunRot; }
        }

        // ---------- markers ----------

        void CollectMarkers()
        {
            foreach (var m in _list) if (m.rt) Destroy(m.rt.gameObject);
            _list.Clear();
            // places (district names, airport, helipads, hospital...) set up by the builder
            foreach (var l in FindObjectsByType<MapLabel>(FindObjectsSortMode.None))
            {
                var t = l.transform;
                Add(l.label, l.kind, () => t ? t.position : (Vector3?)null, null, l.kind == MapLabel.Kind.District);
            }
            foreach (var b in FindObjectsByType<World.BusTravel>(FindObjectsSortMode.None))
            {
                var t = b.transform;
                if (b.GetComponent<World.DrivableCar>()) continue;                  // the bus itself
                Add("Bus", MapLabel.Kind.Bus, () => t ? t.position : (Vector3?)null);
            }
            foreach (var p in FindObjectsByType<PhotoSpot>(FindObjectsSortMode.None))
            {
                var t = p.transform; string id = p.id;
                Add(PhotoAlbum.Has(id) ? "" : "Photo", MapLabel.Kind.Photo, () => t ? t.position : (Vector3?)null);
            }
            var deeds = FindAnyObjectByType<StreetDeedsMission>();
            if (deeds) Add("Needs help", MapLabel.Kind.Help, () => deeds ? deeds.GiverPosition : null);
            Add("Objective", MapLabel.Kind.Objective, () =>
            {
                var m = MissionManager.Active.OrderByDescending(x => x.HudPriority).FirstOrDefault();
                var t = m ? m.ObjectiveTarget : null;
                return t ? t.position : (Vector3?)null;
            });
            foreach (var h in StoryHeroes.All())
            {
                var hero = h;
                Add(StoryText.Mirror(StoryHeroes.NameOf(h)), MapLabel.Kind.Hero, () => hero ? hero.transform.position : (Vector3?)null,
                    () => hero ? hero.transform.eulerAngles.y : 0f, true);
            }
        }

        void Add(string label, MapLabel.Kind kind, System.Func<Vector3?> where, System.Func<float> yaw = null, bool always = false)
        {
            var rt = UiFactory.Rect("Marker_" + kind, _markers);
            rt.sizeDelta = new Vector2(30f, 30f);
            Sprite sprite; Color col; float size = 22f;
            switch (kind)
            {
                case MapLabel.Kind.Hero: sprite = UiSprites.Triangle; col = label == "Nour" ? new Color(0.95f, 0.5f, 0.85f) : new Color(0.35f, 0.8f, 1f); size = 26f; break;
                case MapLabel.Kind.Objective: sprite = UiSprites.Diamond; col = _pal.Accent; size = 26f; break;
                case MapLabel.Kind.Help: sprite = UiSprites.Diamond; col = new Color(1f, 0.8f, 0.28f); break;
                case MapLabel.Kind.Photo: sprite = UiSprites.CircleRing; col = new Color(1f, 0.75f, 0.3f); size = 16f; break;
                case MapLabel.Kind.Bus: sprite = UiSprites.Rounded(4); col = new Color(0.3f, 0.75f, 0.5f); size = 16f; break;
                case MapLabel.Kind.Helipad: sprite = UiSprites.Circle; col = new Color(0.95f, 0.95f, 0.95f); size = 18f; break;
                case MapLabel.Kind.Airport: sprite = UiSprites.Star5; col = new Color(0.55f, 0.75f, 1f); size = 26f; break;
                case MapLabel.Kind.Hospital: sprite = UiSprites.Cross; col = new Color(1f, 0.35f, 0.35f); size = 18f; break;
                case MapLabel.Kind.Boats: sprite = UiSprites.CircleRing; col = new Color(0.3f, 0.85f, 1f); size = 20f; break;
                default: sprite = null; col = _pal.Text; break;
            }
            Image icon = null;
            if (sprite)
            {
                icon = UiFactory.Img(rt, "Icon", sprite, col);
                icon.rectTransform.At(new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(size, size));
                var outline = icon.gameObject.AddComponent<Outline>(); outline.effectColor = new Color(0f, 0f, 0f, 0.7f); outline.effectDistance = new Vector2(1.5f, -1.5f);
            }
            Text text = null;
            if (!string.IsNullOrEmpty(label))
            {
                bool district = kind == MapLabel.Kind.District;
                text = UiFactory.Label(rt, "Label", label, district ? 22 : 13, district ? new Color(1f, 0.97f, 0.9f) : _pal.Text,
                                       TextAnchor.MiddleCenter, district ? UiTheme.Display : UiTheme.Body, FontStyle.Bold, true);
                text.rectTransform.At(new Vector2(0.5f, 0.5f), new Vector2(0f, sprite ? -22f : 0f), new Vector2(320f, 30f));
                text.horizontalOverflow = HorizontalWrapMode.Overflow;
                var o = text.gameObject.AddComponent<Outline>(); o.effectColor = new Color(0f, 0f, 0f, 0.85f); o.effectDistance = new Vector2(1.5f, -1.5f);
            }
            _list.Add(new Marker { rt = rt, icon = icon, label = text, where = where, yaw = yaw, always = always });
        }

        void Draw()
        {
            if (!_cam) return;
            var size = _mapRect.rect.size;
            foreach (var m in _list)
            {
                if (!m.rt) continue;
                Vector3? w = null;
                try { w = m.where(); } catch { }
                if (!w.HasValue) { m.rt.gameObject.SetActive(false); continue; }
                var vp = _cam.WorldToViewportPoint(new Vector3(w.Value.x, 0f, w.Value.z));
                bool inside = vp.x > -0.02f && vp.x < 1.02f && vp.y > -0.02f && vp.y < 1.02f;
                if (!inside && m.always)
                {
                    vp.x = Mathf.Clamp(vp.x, 0.03f, 0.97f); vp.y = Mathf.Clamp(vp.y, 0.04f, 0.96f);   // heroes stay on the edge
                    inside = true;
                }
                m.rt.gameObject.SetActive(inside);
                if (!inside) continue;
                m.rt.anchoredPosition = new Vector2((vp.x - 0.5f) * size.x, (vp.y - 0.5f) * size.y);
                if (m.icon && m.yaw != null) m.icon.rectTransform.localRotation = Quaternion.Euler(0f, 0f, -m.yaw());
            }
        }

        // ---------- UI ----------

        void Build()
        {
            _pal = UiTheme.Current;
            _canvas = UiFactory.Canvas("WorldMapCanvas", 40, transform, true);
            _root = (RectTransform)_canvas.transform;
            var frame = UiFactory.Rect("Map", _root);
            frame.Stretch();
            _group = frame.gameObject.AddComponent<CanvasGroup>();
            _group.alpha = 0f; _group.blocksRaycasts = false; _group.interactable = false;
            UiFactory.Img(frame, "Back", UiSprites.Rounded(2), new Color(0.05f, 0.05f, 0.07f, 1f)).rectTransform.Stretch();
            _mapRect = UiFactory.Rect("Image", frame);
            _mapRect.Stretch();
            _image = _mapRect.gameObject.AddComponent<RawImage>();
            _image.raycastTarget = false;
            _markers = UiFactory.Rect("Markers", _mapRect);
            _markers.Stretch();
            // top bar
            var top = UiFactory.Panel(frame, "Top", _pal, 16, 0.8f, _pal.Panel.A(0.85f), 0.5f);
            top.At(new Vector2(0.5f, 1f), new Vector2(0f, -18f), new Vector2(620f, 0f), new Vector2(0.5f, 1f));
            UiFactory.VLayout(top.gameObject, 20, 20, 10, 12, 2f, TextAnchor.UpperCenter, true);
            _title = UiFactory.Label(top, "Title", "Cairo  -  القاهرة", 26, _pal.Text, TextAnchor.MiddleCenter, UiTheme.Display, FontStyle.Bold);
            _scale = UiFactory.Label(top, "Scale", "", 13, _pal.TextMuted, TextAnchor.MiddleCenter);
            // controls hint
            var hint = UiFactory.Panel(frame, "Hint", _pal, 14, 0.6f, _pal.Panel.A(0.8f), 0.3f);
            hint.At(new Vector2(0.5f, 0f), new Vector2(0f, 20f), new Vector2(980f, 40f), new Vector2(0.5f, 0f));
            var ht = UiFactory.Label(hint, "Text", "Zoom: mouse wheel / Q E / triggers     Move: drag / WASD / left stick     C: back to you     M / Esc / B: close", 14, _pal.TextMuted, TextAnchor.MiddleCenter);
            ht.rectTransform.Stretch();
            // legend
            var leg = UiFactory.Panel(frame, "Legend", _pal, 14, 0.6f, _pal.Panel.A(0.85f), 0.3f);
            leg.At(new Vector2(0f, 0.5f), new Vector2(20f, 0f), new Vector2(190f, 0f), new Vector2(0f, 0.5f));
            UiFactory.VLayout(leg.gameObject, 14, 14, 12, 12, 6f, TextAnchor.UpperLeft, true);
            void Row(Sprite s, Color c, string t)
            {
                var r = UiFactory.Rect("Row", leg);
                UiFactory.HLayout(r.gameObject, 0, 0, 0, 0, 8f, TextAnchor.MiddleLeft);
                UiFactory.Img(r, "I", s, c).Layout(14f, 14f);
                UiFactory.Label(r, "T", t, 13, _pal.Text, TextAnchor.MiddleLeft).Layout(-1f, -1f, 1f);
            }
            Row(UiSprites.Triangle, new Color(0.35f, 0.8f, 1f), "You (Zain / Nour)");
            Row(UiSprites.Diamond, _pal.Accent, "Objective");
            Row(UiSprites.Diamond, new Color(1f, 0.8f, 0.28f), "Someone needs help");
            Row(UiSprites.CircleRing, new Color(1f, 0.75f, 0.3f), "Photo spot");
            Row(UiSprites.Rounded(4), new Color(0.3f, 0.75f, 0.5f), "SUTech bus");
            Row(UiSprites.Circle, Color.white, "Helipad");
            Row(UiSprites.Star5, new Color(0.55f, 0.75f, 1f), "Airport");
            Row(UiSprites.Cross, new Color(1f, 0.35f, 0.35f), "Hospital");
        }
    }

}
