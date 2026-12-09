using System.Collections.Generic;
using UnityEngine;

namespace HeroesOfEgypt.World
{
    /// <summary>
    /// Stops drawing small things once they are too far away to see: a window frame, an AC unit, a sign or a cone a few
    /// hundred metres off is a speck of a few pixels, yet each one still costs a draw call. Looking out over Cairo - from
    /// the Moqattam, from the air ambulance, back along the desert road - the camera had 4,600 of them to draw and the
    /// frame rate halved. A thing is drawn while it is at least about 6 pixels tall (its size against its distance from
    /// the nearest player camera); buildings and landmarks always are. A slice of the scene is looked at every frame, so
    /// things that move or appear are picked up within half a second (at once after a jump: a level starting, a
    /// teleport). Things under a LODGroup look after themselves; nothing is switched off, only not drawn
    /// (Renderer.forceRenderingOff), so game code that shows or hides things is not affected.
    /// </summary>
    public class DetailCuller : MonoBehaviour
    {
        [Tooltip("Drawn while nearer than its size times this (170: about 6 pixels tall on a 1080p screen).")]
        public float sizeRatio = 170f;
        [Tooltip("Renderers looked at each frame.")]
        public int perFrame = 400;
        [Tooltip("Seconds between looks for new renderers.")]
        public float rescanEvery = 12f;

        static DetailCuller _inst;
        readonly List<MeshRenderer> _list = new List<MeshRenderer>();
        readonly HashSet<int> _known = new HashSet<int>();
        readonly List<Vector3> _cams = new List<Vector3>(4);
        int _next;
        float _nextScan;
        Vector3 _lastCam;

        /// <summary>How many small things were left undrawn on the last full sweep (test log).</summary>
        public static int Culled { get; private set; }
        public static int Watched => _inst ? _inst._list.Count : 0;
        int _culledNow, _sweepAt;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Init()
        {
            if (_inst) return;
            var go = new GameObject("Detail culler") { hideFlags = HideFlags.HideInHierarchy };
            DontDestroyOnLoad(go);
            _inst = go.AddComponent<DetailCuller>();
        }

        void OnDisable()
        {
            foreach (var r in _list) if (r && r.forceRenderingOff) r.forceRenderingOff = false;
        }

        void Scan()
        {
            _list.RemoveAll(r => !r);
            foreach (var r in FindObjectsByType<MeshRenderer>(FindObjectsSortMode.None))
            {
                if (!_known.Add(r.GetInstanceID())) continue;
                if (r.GetComponentInParent<LODGroup>() != null) continue;           // a LOD group culls its own
                if (r.gameObject.layer == 5) continue;                               // UI
                if (r.GetComponent<TextMesh>()) continue;                            // labels
                _list.Add(r);
            }
        }

        bool _paused;

        void LateUpdate()
        {
            // the full map looks down on everything from above: draw it all while it is open
            if (UI.WorldMap.IsOpen) { if (!_paused) { _paused = true; OnDisable(); } return; }
            if (_paused) { _paused = false; _lastCam = new Vector3(1e9f, 0f, 0f); }
            if (Time.unscaledTime >= _nextScan) { _nextScan = Time.unscaledTime + rescanEvery; Scan(); }
            _cams.Clear();
            foreach (var c in Camera.allCameras)
                if (c && !c.orthographic && c.targetTexture == null) _cams.Add(c.transform.position);
            if (_cams.Count == 0 || _list.Count == 0) return;
            bool jump = (_cams[0] - _lastCam).sqrMagnitude > 60f * 60f;
            _lastCam = _cams[0];
            int n = jump ? _list.Count : Mathf.Min(_list.Count, perFrame);
            float ratio2 = sizeRatio * sizeRatio;
            for (int i = 0; i < n; i++)
            {
                if (_next >= _list.Count) { _next = 0; Culled = _culledNow; _culledNow = 0; }
                var r = _list[_next++];
                if (!r) continue;
                if (!r.enabled || !r.gameObject.activeInHierarchy) { if (r.forceRenderingOff) r.forceRenderingOff = false; continue; }
                var b = r.bounds;
                var s = b.size;
                float m = Mathf.Max(s.x, Mathf.Max(s.y, s.z));
                float near = float.MaxValue;
                foreach (var c in _cams) near = Mathf.Min(near, b.SqrDistance(c));
                bool off = near > m * m * ratio2;
                if (off) _culledNow++;
                if (r.forceRenderingOff != off) r.forceRenderingOff = off;
            }
        }
    }
}
