using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.EventSystems;

namespace HeroesOfEgypt.UI
{
    /// <summary>An open pop-up (confirm box). Menus give Esc / B to the top one first, and selection returns to where it was.</summary>
    public class UiModal : MonoBehaviour
    {
        static readonly List<UiModal> Open = new List<UiModal>();
        public static UiModal Top
        {
            get
            {
                Open.RemoveAll(m => !m);
                return Open.Count > 0 ? Open[Open.Count - 1] : null;
            }
        }

        public Action onCancel;
        GameObject _previous;

        void OnEnable()
        {
            _previous = EventSystem.current ? EventSystem.current.currentSelectedGameObject : null;
            Open.Add(this);
        }

        void OnDestroy()
        {
            Open.Remove(this);
            if (_previous && _previous.activeInHierarchy && EventSystem.current) EventSystem.current.SetSelectedGameObject(_previous);
        }

        public void Cancel()
        {
            UiAudio.Play(UiAudio.Back);
            var a = onCancel;
            Destroy(gameObject);
            a?.Invoke();
        }

        /// <summary>Call from a menu's Update: true if a pop-up is open (and handled the cancel key).</summary>
        public static bool HandleCancel()
        {
            var top = Top;
            if (!top) return false;
            if (UiInput.CancelPressed()) top.Cancel();
            return true;
        }
    }
}
