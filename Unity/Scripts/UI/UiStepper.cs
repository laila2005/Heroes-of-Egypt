using System;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;

namespace HeroesOfEgypt.UI
{
    /// <summary>"&lt; High &gt;" option picker: left/right (stick, D-pad, arrows) changes the value, Submit/click goes to the next one.</summary>
    public class UiStepper : Selectable, ISubmitHandler, IPointerClickHandler
    {
        public string[] options = new string[0];
        public Text valueText;
        public Action<int> onChanged;
        int _index;

        public int Index
        {
            get => _index;
            set
            {
                if (options == null || options.Length == 0) return;
                _index = (value % options.Length + options.Length) % options.Length;
                if (valueText) valueText.text = options[_index];
            }
        }

        public void Step(int delta)
        {
            if (!IsInteractable() || options == null || options.Length == 0) return;
            Index = _index + delta;
            UiAudio.Play(UiAudio.Move);
            onChanged?.Invoke(_index);
        }

        public override void OnMove(AxisEventData eventData)
        {
            if (eventData.moveDir == MoveDirection.Left) { Step(-1); eventData.Use(); return; }
            if (eventData.moveDir == MoveDirection.Right) { Step(1); eventData.Use(); return; }
            base.OnMove(eventData);
        }

        public void OnSubmit(BaseEventData eventData) => Step(1);

        public void OnPointerClick(PointerEventData eventData)
        {
            if (eventData.button != PointerEventData.InputButton.Left) return;
            // click on the left third steps back, elsewhere forward
            var rt = (RectTransform)transform;
            if (RectTransformUtility.ScreenPointToLocalPointInRectangle(rt, eventData.position, eventData.pressEventCamera, out var local)
                && local.x < rt.rect.xMin + rt.rect.width / 3f) Step(-1);
            else Step(1);
        }
    }
}
