using System.Collections.Generic;
using HeroesOfEgypt.Players;
using HeroesOfEgypt.Story;
using HeroesOfEgypt.UI;
using UnityEngine;

namespace HeroesOfEgypt.Gameplay
{
    /// <summary>One hidden lantern: bobs and turns slowly so a moving glint catches the eye.</summary>
    public class HiddenLantern : MonoBehaviour, IInteractable, World.IHasPrompt
    {
        public string id;
        public Transform model;
        float _t;
        Vector3 _base;

        void Start()
        {
            if (Kindness.LanternTaken(id)) { gameObject.SetActive(false); return; }
            _t = Random.value * 10f;
            if (model) _base = model.localPosition;
            LanternHunt.Register(this);
            // Interact works too (walking into it is enough, but players naturally try E)
            var trigger = gameObject.AddComponent<SphereCollider>();
            trigger.isTrigger = true; trigger.radius = 1.3f; trigger.center = Vector3.up * 0.4f;
        }

        public string Prompt => "Take the hidden lantern";
        public bool Interact(HeroController hero)
        {
            if (!LanternHunt.Instance || hero.CurrentVehicle) return false;
            LanternHunt.Instance.Take(this);
            return true;
        }

        void OnDestroy() => LanternHunt.Unregister(this);

        void Update()
        {
            if (!model) return;
            _t += Time.deltaTime;
            model.localPosition = _base + Vector3.up * (Mathf.Sin(_t * 1.8f) * 0.07f);
            model.localRotation = Quaternion.Euler(0f, _t * 45f, 0f);
        }
    }
}
