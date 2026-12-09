using UnityEngine;
using UnityEngine.InputSystem;

namespace HeroesOfEgypt.UI
{
    /// <summary>Menu keys read straight from the devices, so they work for both players and without a PlayerInput.</summary>
    public static class UiInput
    {
        /// <summary>Esc / gamepad Start.</summary>
        public static bool PausePressed()
        {
            if (Keyboard.current != null && Keyboard.current.escapeKey.wasPressedThisFrame) return true;
            foreach (var pad in Gamepad.all) if (pad.startButton.wasPressedThisFrame) return true;
            return false;
        }

        /// <summary>Esc / Backspace (when not typing) / gamepad B.</summary>
        public static bool CancelPressed()
        {
            if (Keyboard.current != null && Keyboard.current.escapeKey.wasPressedThisFrame) return true;
            foreach (var pad in Gamepad.all) if (pad.buttonEast.wasPressedThisFrame) return true;
            return false;
        }

        /// <summary>Vertical scroll input from sticks, D-pad and arrow keys (-1..1, up positive).</summary>
        public static float ScrollAxis()
        {
            float v = 0f;
            var kb = Keyboard.current;
            if (kb != null)
            {
                if (kb.upArrowKey.isPressed || kb.pageUpKey.isPressed) v += 1f;
                if (kb.downArrowKey.isPressed || kb.pageDownKey.isPressed) v -= 1f;
            }
            foreach (var pad in Gamepad.all)
            {
                float y = pad.rightStick.ReadValue().y + pad.leftStick.ReadValue().y + pad.dpad.ReadValue().y;
                if (Mathf.Abs(y) > 0.2f) v += y;
            }
            return Mathf.Clamp(v, -1f, 1f);
        }

        public static bool AnyGamepad => Gamepad.all.Count > 0;
    }
}
