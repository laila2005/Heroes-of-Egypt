using System.Collections.Generic;
using HeroesOfEgypt.Players;
using HeroesOfEgypt.Story;
using UnityEngine;

namespace HeroesOfEgypt.World
{
    /// <summary>
    /// The Nile's water outline for boats (baked by the scene builder from OpenStreetMap: for every 8 m row along z, the
    /// x-spans that are water). Boats ask IsWater() so they turn back at the banks.
    /// </summary>
    public class NileWater : MonoBehaviour
    {
        public static NileWater Instance { get; private set; }
        public float surfaceY = -0.06f;
        public float zMin = -6000f, rowSize = 8f;
        public int firstRow;
        public int[] rowStart;          // index into spans for each row (rowStart.Length = rows + 1)
        public float[] spans;           // x0, x1 pairs

        void Awake() => Instance = this;
        void OnDestroy() { if (Instance == this) Instance = null; }

        float _check;

        /// <summary>A hero who ends up down in the river (fell off the dock, landed a helicopter on the water) is helped
        /// back onto the Corniche.</summary>
        void Update()
        {
            _check -= Time.deltaTime;
            if (_check > 0f) return;
            _check = 0.5f;
            foreach (var h in StoryHeroes.All())
            {
                if (h == null || h.CurrentVehicle != null || h.CurrentSeat != null) continue;
                var p = h.transform.position;
                if (p.y > surfaceY + 0.35f) continue;
                Vector3 land;
                if (IsWater(p, 0.6f)) { if (!BankPoint(p, out land)) continue; }
                // down at the waterline right against the embankment (walked off the pontoon into that corner): the
                // railing stands between the hero and the bank, so they could never get out by themselves
                else if (!NearWater(p, 1.2f) || !CutOffByRailing(p, out land)) continue;
                {
                    h.Teleport(land);
                    StoryEvents.Toast("Splash! The Nile is for boats - rent a jet car or take Captain Hamada's tour at the dock by Qasr el-Nil Bridge.");
                }
            }
        }

        /// <summary>Down by the water with a Corniche railing between this point and the nearest bank: cut off on the
        /// river side of it.</summary>
        bool CutOffByRailing(Vector3 p, out Vector3 land)
        {
            if (!BankPoint(p, out land)) return false;
            var from = p + Vector3.up * 0.6f; var to = new Vector3(land.x, from.y, land.z);
            var d = to - from;
            if (d.sqrMagnitude < 0.01f) return false;
            foreach (var hit in Physics.RaycastAll(from, d.normalized, d.magnitude, ~0, QueryTriggerInteraction.Ignore))
                if (hit.collider && hit.collider.name.StartsWith("NileRail")) return true;
            return false;
        }

        /// <summary>Is (x, z) on the water or within d metres of it?</summary>
        public bool NearWater(Vector3 p, float d)
        {
            if (rowStart == null || spans == null) return false;
            int r0 = Mathf.FloorToInt((p.z - d - zMin) / rowSize) - firstRow, r1 = Mathf.FloorToInt((p.z + d - zMin) / rowSize) - firstRow;
            for (int r = Mathf.Max(r0, 0); r <= r1 && r + 1 < rowStart.Length; r++)
                for (int i = rowStart[r]; i + 1 < rowStart[r + 1]; i += 2)
                    if (p.x > spans[i] - d && p.x < spans[i + 1] + d) return true;
            return false;
        }

        /// <summary>The nearest dry ground on the bank (beyond the Corniche railing), searching outwards from a point.</summary>
        public bool BankPoint(Vector3 from, out Vector3 land)
        {
            for (float r = 3f; r <= 80f; r += 2f)
                for (int k = 0; k < 24; k++)
                {
                    var q = from + Quaternion.Euler(0f, k * 15f, 0f) * Vector3.forward * r;
                    if (NearWater(q, 2.5f)) continue;
                    if (Physics.Raycast(new Vector3(q.x, 30f, q.z), Vector3.down, out var hit, 60f, ~0, QueryTriggerInteraction.Ignore)
                        && hit.normal.y > 0.7f && hit.point.y < 3f)
                    { land = hit.point + Vector3.up * 0.1f; return true; }
                }
            land = from;
            return false;
        }

        /// <summary>Is (x, z) open water, at least margin metres from the bank?</summary>
        public bool IsWater(Vector3 p, float margin = 0f)
        {
            if (rowStart == null || spans == null) return false;
            int r0 = Mathf.FloorToInt((p.z - margin - zMin) / rowSize) - firstRow, r1 = Mathf.FloorToInt((p.z + margin - zMin) / rowSize) - firstRow;
            for (int r = r0; r <= r1; r++)
            {
                if (r < 0 || r + 1 >= rowStart.Length) return false;
                bool inside = false;
                for (int i = rowStart[r]; i + 1 < rowStart[r + 1]; i += 2)
                    if (p.x > spans[i] + margin && p.x < spans[i + 1] - margin) { inside = true; break; }
                if (!inside) return false;
            }
            return true;
        }
    }
}
