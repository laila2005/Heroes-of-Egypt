using HeroesOfEgypt.Players;
using HeroesOfEgypt.Story;
using HeroesOfEgypt.UI;
using HeroesOfEgypt.World;
using UnityEngine;

namespace HeroesOfEgypt.Missions
{
    /// <summary>
    /// One item of the Orientation Day welcome pack (the student ID, the campus map, the SUTech cap) that the wind blew
    /// across the plaza. It floats at chest height, turns and glows so it is easy to spot; walking into it, or Interact,
    /// picks it up with a chime and a burst of sparks. Built at runtime by <see cref="OrientationMission"/>.
    /// </summary>
    public class WelcomePackItem : MonoBehaviour, IInteractable, IHasPrompt
    {
        public enum Shape { Card, Map, Cap }

        public string label;
        public bool Taken { get; private set; }
        Transform _model;
        float _t;

        public string Prompt => Taken ? null : "Pick up your " + label;

        public bool Interact(HeroController hero)
        {
            if (Taken || hero == null || hero.CurrentVehicle) return false;
            Take();
            return true;
        }

        void Update()
        {
            if (Taken) return;
            _t += Time.deltaTime;
            if (_model)
            {
                _model.localPosition = Vector3.up * (1.05f + Mathf.Sin(_t * 2.2f) * 0.08f);
                _model.localRotation = Quaternion.Euler(0f, _t * 70f, 0f);
            }
            foreach (var h in StoryHeroes.All())
            {
                if (!h || h.CurrentVehicle) continue;
                var d = h.transform.position - transform.position;
                if (Mathf.Abs(d.y) < 2f && new Vector2(d.x, d.z).sqrMagnitude < 1.5f * 1.5f) { Take(); return; }
            }
        }

        void Take()
        {
            Taken = true;
            UiAudio.Play(UiAudio.Pickup);
            Gameplay.LanternHunt.Sparkle(transform.position + Vector3.up * 1.05f);
            gameObject.SetActive(false);
        }

        // ---------------- building ----------------

        static Material _lit;

        static Material Mat(Color c, float glow)
        {
            if (!_lit) _lit = new Material(Shader.Find("Universal Render Pipeline/Lit") ?? Shader.Find("Standard")) { name = "WelcomePack (runtime)" };
            var m = new Material(_lit);
            m.SetColor("_BaseColor", c); m.color = c;
            m.SetFloat("_Smoothness", 0.35f);
            if (glow > 0f) { m.EnableKeyword("_EMISSION"); m.SetColor("_EmissionColor", c * glow); m.globalIlluminationFlags = MaterialGlobalIlluminationFlags.None; }
            return m;
        }

        static GameObject Part(PrimitiveType type, Transform parent, Vector3 pos, Vector3 scale, Material mat, Vector3 euler = default)
        {
            var go = GameObject.CreatePrimitive(type);
            var col = go.GetComponent<Collider>(); if (col) Destroy(col);
            go.transform.SetParent(parent, false);
            go.transform.localPosition = pos; go.transform.localScale = scale; go.transform.localRotation = Quaternion.Euler(euler);
            var r = go.GetComponent<Renderer>();
            r.sharedMaterial = mat; r.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            return go;
        }

        public static WelcomePackItem Create(string label, Shape shape, Vector3 at, Transform parent)
        {
            var root = new GameObject("WelcomePack_" + label.Replace(' ', '_'));
            root.transform.SetParent(parent, false);
            root.transform.position = at;
            var item = root.AddComponent<WelcomePackItem>();
            item.label = label;
            item._t = Random.value * 5f;
            var model = new GameObject("Model").transform;
            model.SetParent(root.transform, false);
            model.localPosition = Vector3.up * 1.05f;
            item._model = model;
            var tilt = new GameObject("Tilt").transform;                         // turned towards the player as it spins
            tilt.SetParent(model, false); tilt.localRotation = Quaternion.Euler(-12f, 0f, 0f);
            switch (shape)
            {
                case Shape.Card:      // the student ID: SUTech teal, a photo square and a white name stripe
                    Part(PrimitiveType.Cube, tilt, Vector3.zero, new Vector3(0.36f, 0.23f, 0.025f), Mat(new Color(0.05f, 0.62f, 0.62f), 0.9f));
                    Part(PrimitiveType.Cube, tilt, new Vector3(-0.1f, 0.01f, -0.016f), new Vector3(0.1f, 0.12f, 0.01f), Mat(new Color(0.95f, 0.85f, 0.7f), 0.3f));
                    Part(PrimitiveType.Cube, tilt, new Vector3(0.07f, -0.05f, -0.016f), new Vector3(0.16f, 0.03f, 0.01f), Mat(Color.white, 0.5f));
                    Part(PrimitiveType.Cube, tilt, new Vector3(0.07f, 0.03f, -0.016f), new Vector3(0.16f, 0.03f, 0.01f), Mat(Color.white, 0.5f));
                    break;
                case Shape.Map:       // the campus map: a cream sheet with green lawns and a red "you are here"
                    Part(PrimitiveType.Cube, tilt, Vector3.zero, new Vector3(0.46f, 0.32f, 0.015f), Mat(new Color(0.97f, 0.93f, 0.8f), 0.45f));
                    Part(PrimitiveType.Cube, tilt, new Vector3(-0.1f, 0.05f, -0.011f), new Vector3(0.14f, 0.12f, 0.008f), Mat(new Color(0.3f, 0.7f, 0.35f), 0.4f));
                    Part(PrimitiveType.Cube, tilt, new Vector3(0.1f, -0.06f, -0.011f), new Vector3(0.12f, 0.08f, 0.008f), Mat(new Color(0.55f, 0.6f, 0.7f), 0.3f));
                    Part(PrimitiveType.Sphere, tilt, new Vector3(0.05f, 0.07f, -0.02f), Vector3.one * 0.045f, Mat(new Color(0.95f, 0.2f, 0.2f), 1.2f));
                    break;
                default:              // the SUTech cap: a red crown and a brim
                    var red = Mat(new Color(0.82f, 0.12f, 0.16f), 0.7f);
                    Part(PrimitiveType.Sphere, model, new Vector3(0f, 0f, 0f), new Vector3(0.26f, 0.15f, 0.26f), red);
                    Part(PrimitiveType.Cylinder, model, new Vector3(0f, -0.045f, 0.14f), new Vector3(0.22f, 0.008f, 0.16f), red);
                    Part(PrimitiveType.Sphere, model, new Vector3(0f, 0.07f, 0f), Vector3.one * 0.04f, Mat(Color.white, 0.6f));
                    break;
            }
            // a warm glow so it catches the eye from across the plaza
            var lightGo = new GameObject("Glow");
            lightGo.transform.SetParent(model, false);
            var l = lightGo.AddComponent<Light>();
            l.type = LightType.Point; l.color = new Color(1f, 0.85f, 0.5f); l.range = 4.5f; l.intensity = 2.5f; l.shadows = LightShadows.None;
            // Interact finds it too (walking into it is enough, but players naturally press E)
            var trigger = root.AddComponent<SphereCollider>();
            trigger.isTrigger = true; trigger.radius = 1.2f; trigger.center = Vector3.up * 0.9f;
            return item;
        }
    }
}
