using System.Collections;
using UnityEngine;

namespace HeroesOfEgypt.World
{
    /// <summary>
    /// Cairo International Airport comes alive: every minute or so an airliner either lands (a 3-degree glide from 6 km out,
    /// touchdown, rolling out and turning off) or takes off (the take-off run, rotation, a steady climb out over the desert).
    /// Scripted flight paths along the runway; the landing gear tucks away once airborne.
    /// </summary>
    public class AirTraffic : MonoBehaviour
    {
        public Transform plane;
        public Transform gear;
        public Vector3 runwayStart, runwayEnd;     // the landing direction: from start towards end
        public float pause = 35f;

        IEnumerator Start()
        {
            if (!plane) yield break;
            Audio.VehicleAudio.Attach(plane.gameObject);
            plane.gameObject.SetActive(false);
            yield return new WaitForSeconds(8f);
            bool landing = true;
            while (true)
            {
                yield return landing ? Land() : TakeOff();
                landing = !landing;
                plane.gameObject.SetActive(false);
                yield return new WaitForSeconds(pause);
            }
        }

        Vector3 Dir { get { var d = runwayEnd - runwayStart; d.y = 0f; return d.normalized; } }

        IEnumerator Land()
        {
            var dir = Dir;
            var touch = runwayStart + dir * 350f;
            var from = touch - dir * 6000f + Vector3.up * 320f;
            plane.gameObject.SetActive(true);
            if (gear) gear.gameObject.SetActive(true);
            // the approach: 75 m/s down the glide path
            float len = Vector3.Distance(from, touch), t = 0f;
            while (t < len)
            {
                t += 75f * Time.deltaTime;
                var p = Vector3.Lerp(from, touch, t / len);
                Pose(p, dir, -3f + (t > len - 300f ? Mathf.Lerp(0f, 6f, (t - (len - 300f)) / 300f) : 0f));   // flare before touchdown
                yield return null;
            }
            // the roll-out: 70 m/s braking to 15 m/s
            float speed = 70f, s = 0f, rollout = Vector3.Distance(touch, runwayEnd) - 600f;
            while (s < rollout)
            {
                speed = Mathf.Max(15f, speed - 4.5f * Time.deltaTime);
                s += speed * Time.deltaTime;
                Pose(touch + dir * s, dir, Mathf.Lerp(3f, 0f, Mathf.Clamp01(s / 120f)));
                yield return null;
            }
        }

        IEnumerator TakeOff()
        {
            var dir = Dir;
            var p = runwayStart + dir * 100f;
            plane.gameObject.SetActive(true);
            if (gear) gear.gameObject.SetActive(true);
            float speed = 0f, climbed = 0f, pitch = 0f;
            // the take-off run
            while (speed < 78f)
            {
                speed += 2.6f * Time.deltaTime;
                p += dir * speed * Time.deltaTime;
                Pose(p, dir, 0f);
                yield return null;
            }
            // rotate and climb out to 6 km
            float dist = 0f;
            while (dist < 6500f)
            {
                speed = Mathf.Min(95f, speed + 1.5f * Time.deltaTime);
                pitch = Mathf.MoveTowards(pitch, 9f, 4f * Time.deltaTime);
                var step = speed * Time.deltaTime;
                p += dir * step * Mathf.Cos(pitch * Mathf.Deg2Rad) + Vector3.up * step * Mathf.Sin(pitch * Mathf.Deg2Rad);
                dist += step; climbed = p.y;
                if (gear && climbed > 60f) gear.gameObject.SetActive(false);
                Pose(p, dir, pitch);
                yield return null;
            }
        }

        void Pose(Vector3 p, Vector3 dir, float pitchUp)
        {
            plane.position = p;
            plane.rotation = Quaternion.LookRotation(dir) * Quaternion.Euler(-pitchUp, 0f, 0f);
        }
    }
}
