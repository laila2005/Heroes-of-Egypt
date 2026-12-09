#if UNITY_EDITOR
using System;
using System.Collections;
using System.IO;
using System.Threading.Tasks;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace HeroesOfEgypt.Core
{
    /// <summary>
    /// Editor-only video capture for the demo trailer (started by the CaptureBridge "rec" step). The game runs at a fixed
    /// step (Time.captureFramerate), so however slowly the frames are written, the footage plays back smoothly at fps.
    /// Each frame is a JPG: <folder>/f_00000.jpg ... Either the Game view with its HUD (ScreenCapture), a hero's own
    /// camera without the HUD, or a free cinema camera whose pose comes from <see cref="Pose"/> for t = 0..1.
    /// </summary>
    public class FrameRecorder : MonoBehaviour
    {
        public static bool Active { get; private set; }

        public string folder;
        public int frames = 150, fps = 30, width = 1920, height = 1080;
        public bool hud;
        public Camera sourceCam;                                       // a hero camera (no HUD)
        public Func<float, (Vector3 pos, Vector3 look, float fov)> Pose; // a free camera along a path
        public Action<int> OnDone;

        Camera _cam;
        RenderTexture _rt;
        Texture2D _tex;
        Task _lastWrite = Task.CompletedTask;

        void Start()
        {
            Active = true;
            Directory.CreateDirectory(folder);
            foreach (var f in Directory.GetFiles(folder, "f_*.jpg")) File.Delete(f);
            Time.captureFramerate = fps;
            if (!hud && Pose != null)
            {
                var go = new GameObject("_RecCam");
                go.transform.SetParent(transform, false);
                _cam = go.AddComponent<Camera>();
                _cam.nearClipPlane = 0.1f; _cam.farClipPlane = 7000f; _cam.enabled = false;
                var data = go.AddComponent<UniversalAdditionalCameraData>();
                data.renderPostProcessing = true; data.antialiasing = AntialiasingMode.SubpixelMorphologicalAntiAliasing;
                data.antialiasingQuality = AntialiasingQuality.High;
            }
            _rt = new RenderTexture(width, height, 24, RenderTextureFormat.ARGB32) { antiAliasing = 1 };
            _tex = new Texture2D(width, height, TextureFormat.RGB24, false);
            StartCoroutine(Run());
        }

        IEnumerator Run()
        {
            for (int i = 0; i < frames; i++)
            {
                yield return new WaitForEndOfFrame();
                float t = frames <= 1 ? 0f : i / (float)(frames - 1);
                if (hud)
                {
                    var shot = ScreenCapture.CaptureScreenshotAsTexture();
                    Save(shot, i);
                    Destroy(shot);
                    continue;
                }
                Camera cam = sourceCam;
                if (_cam != null && Pose != null)
                {
                    var p = Pose(t);
                    _cam.transform.position = p.pos;
                    _cam.transform.rotation = Quaternion.LookRotation((p.look - p.pos).sqrMagnitude > 1e-6f ? p.look - p.pos : Vector3.forward);
                    _cam.fieldOfView = p.fov;
                    float above = Mathf.Max(0f, p.pos.y);              // high above the city: clip planes that grow with height
                    _cam.nearClipPlane = Mathf.Clamp(above * 0.004f, 0.1f, 15f);
                    _cam.farClipPlane = Mathf.Max(7000f, above * 2.5f);
                    cam = _cam;
                }
                if (cam == null) break;
                var prevTarget = cam.targetTexture; var prevRect = cam.rect;
                cam.targetTexture = _rt; cam.rect = new Rect(0, 0, 1, 1);
                var req = new RenderPipeline.StandardRequest { destination = _rt };
                if (RenderPipeline.SupportsRenderRequest(cam, req)) RenderPipeline.SubmitRenderRequest(cam, req);
                else cam.Render();
                cam.targetTexture = prevTarget; cam.rect = prevRect;
                var prev = RenderTexture.active; RenderTexture.active = _rt;
                _tex.ReadPixels(new Rect(0, 0, width, height), 0, 0); _tex.Apply(false);
                RenderTexture.active = prev;
                Save(_tex, i);
            }
            _lastWrite.Wait();
            Finish();
        }

        void Save(Texture2D tex, int i)
        {
            byte[] jpg = tex.EncodeToJPG(93);
            string path = Path.Combine(folder, $"f_{i:00000}.jpg");
            _lastWrite.Wait();                                     // one write in flight: the disk never falls behind
            _lastWrite = Task.Run(() => File.WriteAllBytes(path, jpg));
        }

        void Finish()
        {
            int n = Directory.GetFiles(folder, "f_*.jpg").Length;
            Time.captureFramerate = 0;
            Active = false;
            OnDone?.Invoke(n);
            Destroy(gameObject);
        }

        void OnDestroy()
        {
            if (Active) { Time.captureFramerate = 0; Active = false; }
            if (_rt) { _rt.Release(); Destroy(_rt); }
            if (_tex) Destroy(_tex);
        }
    }
}
#endif
