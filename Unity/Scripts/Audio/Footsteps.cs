using System.Collections.Generic;
using HeroesOfEgypt.Players;
using HeroesOfEgypt.Gameplay;
using UnityEngine;

namespace HeroesOfEgypt.Audio
{
    /// <summary>
    /// A hero's footsteps: one step per stride of real movement (no tapping on the spot against a wall), faster and
    /// heavier when running, a thud after a jump, and the sound of what is underfoot: stone tiles, asphalt, sand, grass.
    /// Added to every hero by HeroController.
    /// </summary>
    [RequireComponent(typeof(HeroController))]
    public class Footsteps : MonoBehaviour
    {
        HeroController _hero;
        CharacterController _cc;
        AudioSource _src;
        Vector3 _last;
        float _dist, _air;
        bool _wasGrounded = true;
        float _pitch = 1f;
        static readonly Dictionary<int, string> SurfaceCache = new Dictionary<int, string>();
        static readonly RaycastHit[] Hits = new RaycastHit[8];

        void Awake()
        {
            _hero = GetComponent<HeroController>();
            _cc = GetComponent<CharacterController>();
            _src = SoundBank.Source3D(gameObject, 2f, 28f, false, 100);
            _src.dopplerLevel = 0f;
            _last = transform.position;
        }

        void Start() => _pitch = StoryHeroesId() == HeroId.Nour ? 1.07f : 0.97f;

        HeroId StoryHeroesId() => Story.StoryHeroes.IdOf(_hero);

        void Update()
        {
            var p = transform.position;
            var d = p - _last; d.y = 0f;
            _last = p;
            if (_hero.CurrentVehicle != null || _hero.CurrentSeat != null) { _dist = 0f; _air = 0f; _wasGrounded = true; return; }
            float dt = Mathf.Max(Time.deltaTime, 1e-4f);
            bool grounded = !_cc || _cc.isGrounded;
            if (!grounded) { _air += dt; _wasGrounded = false; return; }
            if (!_wasGrounded)
            {
                if (_air > 0.35f) Play(SoundBank.Get("Foot_Land"), 0.75f);
                else if (_air > 0.12f) Step(0.6f);
                _air = 0f; _wasGrounded = true;
                _dist = 0f;
            }
            float step = d.magnitude;
            if (step > 2.5f) { _dist = 0f; return; }                      // teleported
            float speed = step / dt;
            if (speed < 0.35f) { _dist = Mathf.Min(_dist, 0.3f); return; }
            // a walking stride is ~0.75 m, a run ~1.5 m, a sprint ~1.8 m
            float stride = Mathf.Lerp(0.72f, 1.75f, Mathf.InverseLerp(1.6f, 7f, speed));
            _dist += step;
            if (_dist >= stride)
            {
                _dist -= stride;
                Step(Mathf.Lerp(0.42f, 0.95f, Mathf.InverseLerp(1.2f, 7f, speed)));
            }
        }

        void Step(float volume)
        {
            Play(SoundBank.Pick("Foot_" + Surface()), volume);
        }

        void Play(AudioClip c, float volume)
        {
            if (!c) return;
            _src.pitch = _pitch * Random.Range(0.93f, 1.07f);
            _src.PlayOneShot(c, volume * Random.Range(0.85f, 1f));
        }

        /// <summary>What the hero stands on, from the name of the ground's material or object.</summary>
        string Surface()
        {
            int n = Physics.RaycastNonAlloc(transform.position + Vector3.up * 0.4f, Vector3.down, Hits, 1.6f, ~0, QueryTriggerInteraction.Ignore);
            Collider best = null; float bestD = float.MaxValue;
            for (int i = 0; i < n; i++)
            {
                var c = Hits[i].collider;
                if (c.transform.IsChildOf(transform)) continue;
                if (Hits[i].distance < bestD) { bestD = Hits[i].distance; best = c; }
            }
            if (!best) return "Tile";
            int id = best.GetInstanceID();
            if (SurfaceCache.TryGetValue(id, out var s)) return s;
            string key = best.name;
            var r = best.GetComponent<Renderer>();
            if (r && r.sharedMaterial) key += " " + r.sharedMaterial.name;
            if (best is TerrainCollider) key += " sand";
            key = key.ToLowerInvariant();
            if (Has(key, "grass", "lawn", "garden", "park", "turf", "field")) s = "Grass";
            else if (Has(key, "sand", "desert", "dirt", "soil", "dust", "earth", "mud", "gravel")) s = "Sand";
            else if (Has(key, "asphalt", "road", "street", "lane", "tarmac", "highway", "bridge", "flyover")) s = "Asphalt";
            else s = "Tile";
            SurfaceCache[id] = s;
            return s;
        }

        static bool Has(string s, params string[] words)
        {
            foreach (var w in words) if (s.Contains(w)) return true;
            return false;
        }
    }
}
