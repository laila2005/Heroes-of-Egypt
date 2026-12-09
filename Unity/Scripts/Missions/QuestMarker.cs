using System;
using System.Collections.Generic;
using HeroesOfEgypt.Gameplay;
using HeroesOfEgypt.Players;
using HeroesOfEgypt.Story;
using HeroesOfEgypt.UI;
using HeroesOfEgypt.World;
using UnityEngine;
using UnityEngine.AI;
using Random = UnityEngine.Random;

namespace HeroesOfEgypt.Missions
{
    /// <summary>A gold gem bobbing and turning above someone who needs help (seen from far, day and night).</summary>
    public class QuestMarker : MonoBehaviour
    {
        Transform _gem;
        float _t;

        public static QuestMarker Attach(Transform target, float height, Material mat)
        {
            var go = new GameObject("QuestMarker");
            go.transform.position = target.position + Vector3.up * height;
            go.transform.SetParent(target, true);
            var s = target.lossyScale;
            go.transform.localScale = new Vector3(1f / Mathf.Max(0.01f, s.x), 1f / Mathf.Max(0.01f, s.y), 1f / Mathf.Max(0.01f, s.z));
            var m = go.AddComponent<QuestMarker>();
            var gem = new GameObject("Gem");
            gem.transform.SetParent(go.transform, false);
            gem.AddComponent<MeshFilter>().sharedMesh = GemMesh();
            var r = gem.AddComponent<MeshRenderer>();
            if (mat) r.sharedMaterial = mat;
            r.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            var l = go.AddComponent<Light>();
            l.type = LightType.Point; l.range = 5f; l.intensity = 2.5f; l.color = new Color(1f, 0.78f, 0.3f); l.shadows = LightShadows.None;
            m._gem = gem.transform;
            return m;
        }

        float _near = 99f, _check, _size = 1f;

        void Update()
        {
            _t += Time.deltaTime;
            if (!_gem) return;
            // seen from far away, but small and out of the way while you stand there talking to them
            if ((_check -= Time.deltaTime) <= 0f)
            {
                _check = 0.25f; _near = 99f;
                foreach (var h in StoryHeroes.All()) if (h) _near = Mathf.Min(_near, Vector3.Distance(h.transform.position, transform.position));
            }
            _size = Mathf.MoveTowards(_size, Mathf.Lerp(0.45f, 1f, Mathf.InverseLerp(3f, 9f, _near)), Time.deltaTime * 2f);
            _gem.localScale = Vector3.one * _size;
            _gem.localPosition = Vector3.up * (Mathf.Sin(_t * 2.4f) * 0.13f * _size);
            _gem.localRotation = Quaternion.Euler(0f, _t * 140f, 0f);
        }

        static Mesh _mesh;
        static Mesh GemMesh()
        {
            if (_mesh) return _mesh;
            // an elongated octahedron with flat faces (one normal per face)
            Vector3 top = new Vector3(0f, 0.32f, 0f), bottom = new Vector3(0f, -0.32f, 0f);
            Vector3[] ring = { new Vector3(0.2f, 0f, 0f), new Vector3(0f, 0f, 0.2f), new Vector3(-0.2f, 0f, 0f), new Vector3(0f, 0f, -0.2f) };
            var v = new List<Vector3>(); var n = new List<Vector3>(); var t = new List<int>();
            void Tri(Vector3 a, Vector3 b, Vector3 c)
            {
                var nn = Vector3.Cross(b - a, c - a).normalized;
                int k = v.Count; v.Add(a); v.Add(b); v.Add(c); n.Add(nn); n.Add(nn); n.Add(nn); t.Add(k); t.Add(k + 1); t.Add(k + 2);
            }
            for (int i = 0; i < 4; i++)
            {
                var a = ring[i]; var b = ring[(i + 1) % 4];
                Tri(top, b, a);
                Tri(bottom, a, b);
            }
            _mesh = new Mesh { name = "QuestGem" };
            _mesh.SetVertices(v); _mesh.SetNormals(n); _mesh.SetTriangles(t, 0);
            _mesh.RecalculateBounds();
            return _mesh;
        }
    }
}
