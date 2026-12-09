using System;
using System.Collections;
using System.IO;
using HeroesOfEgypt.Players;
using HeroesOfEgypt.Story;
using HeroesOfEgypt.UI;
using HeroesOfEgypt.World;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace HeroesOfEgypt.Gameplay
{
    /// <summary>
    /// "My Cairo" photo album: gold camera stands near the city's landmarks. Press Interact at one and the hero takes a real
    /// photo of the landmark (rendered from their eyes): a flash, a shutter, and the picture slides in as a polaroid with a
    /// true fact about the place. Every new landmark goes into the album (+20 reputation, counts for today's good deeds),
    /// and the photos are saved as PNGs in the player's album folder to keep.
    /// </summary>
    public static class PhotoAlbum
    {
        public static int Total { get; set; }
        public static event Action<Texture2D, string, string, bool, int> Snapped;   // photo, title, fact, new?, count

        public static int Count => Kindness.LoadInt("HoE.Photos.Count", 0);
        public static bool Has(string id) => Kindness.LoadInt("HoE.Photo." + id, 0) == 1;
        public static string Folder => Path.Combine(Application.persistentDataPath, "Album");

        static bool _busy;

        /// <summary>Take the photo (a short coroutine on the stand). Returns false while another photo is being taken.</summary>
        public static bool Snap(PhotoSpot spot, HeroController hero)
        {
            if (_busy || !spot || !hero) return false;
            spot.StartCoroutine(SnapRoutine(spot, hero));
            return true;
        }

        static IEnumerator SnapRoutine(PhotoSpot spot, HeroController hero)
        {
            _busy = true;
            UiAudio.Play("Shutter");
            yield return new WaitForEndOfFrame();
            Texture2D tex = null;
            try { tex = Render(spot, hero); }
            catch (Exception e) { Debug.LogWarning("[HoE Photo] could not take the photo: " + e.Message); }
            bool isNew = !Has(spot.id);
            int count = Count;
            if (isNew)
            {
                Kindness.SaveInt("HoE.Photo." + spot.id, 1);
                count++;
                Kindness.SaveInt("HoE.Photos.Count", count);
                Kindness.PhotoTaken(spot.landmarkName, count, Total);
            }
            if (tex && !HeroReputation.Sandbox)
            {
                try
                {
                    Directory.CreateDirectory(Folder);
                    string file = $"{spot.id}_{DateTime.Now:yyyyMMdd_HHmmss}.png";
                    File.WriteAllBytes(Path.Combine(Folder, file), tex.EncodeToPNG());
                }
                catch (Exception e) { Debug.LogWarning("[HoE Photo] could not save the photo: " + e.Message); }
            }
            Snapped?.Invoke(tex, spot.landmarkName, spot.fact, isNew, count);
            yield return new WaitForSeconds(1f);
            _busy = false;
        }

        /// <summary>The photo, from just in front of the hero's eyes, framed on the landmark.</summary>
        static Texture2D Render(PhotoSpot spot, HeroController hero)
        {
            const int W = 960, H = 640;
            var subject = spot.Subject;
            var eye = hero.transform.position + Vector3.up * 1.65f;
            var dir = subject - eye;
            if (dir.sqrMagnitude < 1f) dir = hero.transform.forward;
            var go = new GameObject("_PhotoCam");
            var cam = go.AddComponent<Camera>();
            cam.enabled = false;
            cam.nearClipPlane = 0.3f; cam.farClipPlane = 4000f;
            cam.fieldOfView = Mathf.Clamp(2f * Mathf.Atan2(spot.subjectHeight * 0.75f, dir.magnitude) * Mathf.Rad2Deg, 28f, 62f);
            var data = go.AddComponent<UniversalAdditionalCameraData>();
            data.renderPostProcessing = true; data.antialiasing = AntialiasingMode.FastApproximateAntialiasing;
            go.transform.position = eye + dir.normalized * 0.5f;                    // in front of the hero's own head
            go.transform.rotation = Quaternion.LookRotation(dir.normalized);
            var rt = new RenderTexture(W, H, 24, RenderTextureFormat.ARGB32);
            cam.targetTexture = rt;
            var req = new RenderPipeline.StandardRequest { destination = rt };
            if (RenderPipeline.SupportsRenderRequest(cam, req)) RenderPipeline.SubmitRenderRequest(cam, req);
            else cam.Render();
            var prev = RenderTexture.active; RenderTexture.active = rt;
            var tex = new Texture2D(W, H, TextureFormat.RGB24, false) { name = "Photo " + spot.landmarkName };
            tex.ReadPixels(new Rect(0, 0, W, H), 0, 0); tex.Apply();
            RenderTexture.active = prev;
            cam.targetTexture = null;
            rt.Release(); UnityEngine.Object.Destroy(rt);
            UnityEngine.Object.Destroy(go);
            return tex;
        }
    }

}
