using System;
using System.IO;
using System.Linq;
using System.Reflection;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace HeroesOfEgypt.EditorTools
{
    /// <summary>
    /// Editor only (nothing in the game changes): a clean Scene view for showing the project. Deselects everything, hides
    /// the NavMesh drawing (AI Navigation overlay "Show NavMesh") and the gizmos, switches to Shaded, and frames a
    /// showcase view. Menu: Heroes of Egypt / Tidy Scene View for the Demo. The test bridge can ask for it too: write
    /// Captures/tidy_request.json {"id": "...", "pivot": [x,y,z], "yaw": .., "pitch": .., "size": .., "shot": true}; it
    /// answers in Captures/&lt;id&gt;_log.txt and saves a screenshot of the Scene view window as Captures/&lt;id&gt;_sceneview.png.
    /// </summary>
    [InitializeOnLoad]
    public static class SceneViewTidy
    {
        [Serializable] class TidyRequest
        {
            public string id = "tidy";
            public float[] pivot;
            public float yaw = 220f, pitch = 22f, size = 260f;
            public bool shot = true;
            public bool gizmos;            // keep the gizmos on
            public bool tall;              // also list tall, thin things (masts, beams) in the log
        }

        static readonly string Dir = Path.GetFullPath(Path.Combine(Application.dataPath, "../../Captures"));
        static string RequestPath => Path.Combine(Dir, "tidy_request.json");
        static double _nextPoll;
        static TidyRequest _pendingShot; static int _shotWait;

        static SceneViewTidy() { EditorApplication.update += Poll; }

        [MenuItem("Heroes of Egypt/Tidy Scene View for the Demo")]
        static void TidyMenu() => Debug.Log("[HoE Tidy] " + Tidy(new TidyRequest()));

        static void Poll()
        {
            if (_pendingShot != null)
            {
                if (--_shotWait > 0) { SceneView.lastActiveSceneView?.Repaint(); return; }
                var r = _pendingShot; _pendingShot = null;
                string shot = Screenshot(r.id);
                File.AppendAllText(Path.Combine(Dir, r.id + "_log.txt"), shot + Environment.NewLine + "DONE " + DateTime.Now.ToString("HH:mm:ss") + Environment.NewLine);
                return;
            }
            if (EditorApplication.timeSinceStartup < _nextPoll) return;
            _nextPoll = EditorApplication.timeSinceStartup + 1.0;
            if (EditorApplication.isPlayingOrWillChangePlaymode || EditorApplication.isCompiling) return;
            if (!File.Exists(RequestPath)) return;
            string json = File.ReadAllText(RequestPath);
            File.Delete(RequestPath);
            var req = JsonUtility.FromJson<TidyRequest>(json) ?? new TidyRequest();
            string report;
            try { report = Tidy(req) + (req.tall ? TallThings() : ""); }
            catch (Exception e) { report = "FAILED " + e; }
            File.WriteAllText(Path.Combine(Dir, req.id + "_log.txt"), report + Environment.NewLine);
            if (req.shot) { _pendingShot = req; _shotWait = 30; }
            else File.AppendAllText(Path.Combine(Dir, req.id + "_log.txt"), "DONE " + DateTime.Now.ToString("HH:mm:ss") + Environment.NewLine);
        }

        static string Tidy(TidyRequest r)
        {
            var sb = new System.Text.StringBuilder();
            // 1) nothing selected: no orange outline, and no NavMeshSurface inspector asking for the NavMesh to be drawn
            Selection.objects = new UnityEngine.Object[0];
            Selection.activeObject = null;
            sb.AppendLine("selection cleared");

            // 2) the NavMesh drawing off (AI Navigation overlay toggles live in UnityEditor.AI.NavMeshVisualizationSettings)
            var vis = AppDomain.CurrentDomain.GetAssemblies().Select(a => a.GetType("UnityEditor.AI.NavMeshVisualizationSettings", false)).FirstOrDefault(t => t != null);
            if (vis != null)
            {
                foreach (var name in new[] { "showNavMesh", "showHeightMesh", "showNavMeshPortals", "showNavMeshLinks", "showAgentPath",
                                             "showAgentPathInfo", "showAgentNeighbours", "showAgentWalls", "showAgentAvoidance", "showObstacleCarveHull" })
                {
                    var p = vis.GetProperty(name, BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic);
                    if (p != null && p.CanWrite && p.PropertyType == typeof(bool)) { p.SetValue(null, false); sb.AppendLine($"NavMesh display: {name} off"); }
                }
                var count = vis.GetProperty("showNavigation", BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic);
                if (count != null) sb.AppendLine("NavMesh display requests: " + count.GetValue(null));
            }
            else sb.AppendLine("NavMeshVisualizationSettings not found");

            // 3) selection outline / wire off, and the gizmos (trigger zones, colliders, icons) hidden
            var annot = typeof(Editor).Assembly.GetType("UnityEditor.AnnotationUtility");
            foreach (var name in new[] { "showSelectionOutline", "showSelectionWire" })
            {
                var p = annot?.GetProperty(name, BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic);
                if (p != null && p.CanWrite) { p.SetValue(null, false); sb.AppendLine(name + " off"); }
            }

            // 4) every Scene view: Shaded, gizmos hidden, no grid; the main one framed on the showcase view
            foreach (SceneView sv in SceneView.sceneViews)
            {
                sv.cameraMode = SceneView.GetBuiltinCameraMode(DrawCameraMode.Textured);
                sv.drawGizmos = r.gizmos;
                sv.showGrid = false;
                sv.sceneLighting = true;
                sv.in2DMode = false;
            }
            var main = SceneView.lastActiveSceneView ?? (SceneView.sceneViews.Count > 0 ? (SceneView)SceneView.sceneViews[0] : null);
            if (main == null) { sb.AppendLine("no Scene view open"); return sb.ToString(); }
            if (r.pivot != null && r.pivot.Length == 3)
            {
                main.LookAt(new Vector3(r.pivot[0], r.pivot[1], r.pivot[2]), Quaternion.Euler(r.pitch, r.yaw, 0f), r.size, false, true);
                sb.AppendLine($"framed: pivot ({r.pivot[0]},{r.pivot[1]},{r.pivot[2]}) yaw {r.yaw} pitch {r.pitch} size {r.size}");
            }
            main.Repaint();

            // 5) keep it: save the scene if it has unsaved changes (camera and view settings live in the editor layout)
            var scene = EditorSceneManager.GetActiveScene();
            sb.AppendLine($"scene {scene.path}, unsaved changes: {scene.isDirty}");
            if (scene.isDirty) sb.AppendLine("saved: " + EditorSceneManager.SaveScene(scene));
            return sb.ToString();
        }

        static string TallThings()
        {
            var sb = new System.Text.StringBuilder("tall thin renderers (over 40 m high, under 6 m wide):\n");
            int n = 0;
            foreach (var r in UnityEngine.Object.FindObjectsByType<Renderer>(FindObjectsSortMode.None))
            {
                var b = r.bounds;
                if (b.size.y < 40f || Mathf.Max(b.size.x, b.size.z) > 6f) continue;
                if (++n > 40) { sb.AppendLine("  ..."); break; }
                var t = r.transform;
                sb.AppendLine($"  {t.name} <- {(t.parent ? t.parent.name : "-")} <- {(t.parent && t.parent.parent ? t.parent.parent.name : "-")}: centre ({b.center.x:0},{b.center.y:0},{b.center.z:0}) size ({b.size.x:0.0},{b.size.y:0},{b.size.z:0.0}) {r.GetType().Name}");
            }
            return sb.ToString();
        }

        /// <summary>The Scene view window as it looks on screen (grabbed from its own view, so other windows on top don't matter).</summary>
        static string Screenshot(string id)
        {
            var sv = SceneView.lastActiveSceneView;
            if (sv == null) return "screenshot: no Scene view";
            string path = Path.Combine(Dir, id + "_sceneview.png");
            try
            {
                var parent = typeof(EditorWindow).GetField("m_Parent", BindingFlags.Instance | BindingFlags.NonPublic)?.GetValue(sv);
                var grab = parent?.GetType().GetMethod("GrabPixels", BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public);
                if (grab != null)
                {
                    var pos = sv.position;
                    float ppp = EditorGUIUtility.pixelsPerPoint;
                    int w = Mathf.RoundToInt(pos.width * ppp), h = Mathf.RoundToInt(pos.height * ppp);
                    var rt = new RenderTexture(w, h, 0, RenderTextureFormat.ARGB32);
                    grab.Invoke(parent, new object[] { rt, new Rect(0, 0, w, h) });
                    var prev = RenderTexture.active; RenderTexture.active = rt;
                    var tex = new Texture2D(w, h, TextureFormat.RGB24, false);
                    tex.ReadPixels(new Rect(0, 0, w, h), 0, 0);
                    var px = tex.GetPixels32(); var flipped = new Color32[px.Length];   // the view's pixels come top row first
                    for (int row = 0; row < h; row++) Array.Copy(px, row * w, flipped, (h - 1 - row) * w, w);
                    tex.SetPixels32(flipped); tex.Apply();
                    RenderTexture.active = prev;
                    File.WriteAllBytes(path, tex.EncodeToPNG());
                    UnityEngine.Object.DestroyImmediate(tex); rt.Release(); UnityEngine.Object.DestroyImmediate(rt);
                    return $"screenshot (window, {w}x{h}): {path}";
                }
            }
            catch (Exception e) { Debug.LogWarning("[HoE Tidy] window grab failed: " + e.Message); }
            // fallback: the Scene view camera's own picture (no overlays)
            var cam = sv.camera;
            var rt2 = new RenderTexture(1600, 900, 24);
            var prevT = cam.targetTexture; cam.targetTexture = rt2; cam.Render(); cam.targetTexture = prevT;
            var prev2 = RenderTexture.active; RenderTexture.active = rt2;
            var t2 = new Texture2D(1600, 900, TextureFormat.RGB24, false); t2.ReadPixels(new Rect(0, 0, 1600, 900), 0, 0); t2.Apply();
            RenderTexture.active = prev2;
            File.WriteAllBytes(path, t2.EncodeToPNG());
            UnityEngine.Object.DestroyImmediate(t2); rt2.Release(); UnityEngine.Object.DestroyImmediate(rt2);
            return "screenshot (camera only): " + path;
        }
    }
}
