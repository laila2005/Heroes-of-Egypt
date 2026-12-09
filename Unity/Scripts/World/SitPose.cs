using UnityEngine;

namespace HeroesOfEgypt.World
{
    /// <summary>
    /// A sitting pose for characters that have no sit animation (the Quaternius rigs): after the Animator has played
    /// Idle, bend the legs so the thighs point forward and the shins hang down. Works in world space, so it does not
    /// depend on how each bone's local axes are set up.
    /// </summary>
    public class SitPose : MonoBehaviour
    {
        public bool sitting;

        Transform _uL, _lL, _fL, _uR, _lR, _fR, _hips;
        float _hipHeight = -1f;

        void Awake()
        {
            foreach (var t in GetComponentsInChildren<Transform>(true))
            {
                switch (t.name)
                {
                    case "UpperLeg.L": _uL = t; break;
                    case "LowerLeg.L": _lL = t; break;
                    case "Foot.L": _fL = t; break;
                    case "UpperLeg.R": _uR = t; break;
                    case "LowerLeg.R": _lR = t; break;
                    case "Foot.R": _fR = t; break;
                    case "Hips": _hips = t; break;
                }
            }
            if (_uL == null)                                          // Humanoid rigs (e.g. RenderPeople): ask the avatar
            {
                var an = GetComponentInChildren<Animator>();
                if (an != null && an.isHuman)
                {
                    _uL = an.GetBoneTransform(HumanBodyBones.LeftUpperLeg); _lL = an.GetBoneTransform(HumanBodyBones.LeftLowerLeg);
                    _fL = an.GetBoneTransform(HumanBodyBones.LeftFoot); _uR = an.GetBoneTransform(HumanBodyBones.RightUpperLeg);
                    _lR = an.GetBoneTransform(HumanBodyBones.RightLowerLeg); _fR = an.GetBoneTransform(HumanBodyBones.RightFoot);
                    _hips = an.GetBoneTransform(HumanBodyBones.Hips);
                }
            }
        }

        /// <summary>How high the hips are above this object's origin when standing.</summary>
        public float HipHeight
        {
            get
            {
                if (_hipHeight < 0f) _hipHeight = _hips ? Mathf.Max(0.3f, _hips.position.y - transform.position.y) : 0.9f;
                return _hipHeight;
            }
        }

        void Start() { _ = HipHeight; }

        void LateUpdate()
        {
            if (!sitting) return;
            Vector3 fwd = transform.forward, down = Vector3.down;
            Bend(_uL, _lL, fwd + down * 0.08f + -transform.right * 0.06f);
            Bend(_uR, _lR, fwd + down * 0.08f + transform.right * 0.06f);
            Bend(_lL, _fL, down + fwd * 0.12f);
            Bend(_lR, _fR, down + fwd * 0.12f);
        }

        static void Bend(Transform bone, Transform child, Vector3 dir)
        {
            if (bone == null || child == null) return;
            var cur = child.position - bone.position;
            if (cur.sqrMagnitude < 1e-6f) return;
            bone.rotation = Quaternion.FromToRotation(cur.normalized, dir.normalized) * bone.rotation;
        }
    }
}
