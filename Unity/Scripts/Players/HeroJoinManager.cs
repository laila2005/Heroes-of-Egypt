using System.Collections.Generic;
using System.Linq;
using HeroesOfEgypt.Gameplay;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.InputSystem.Users;

namespace HeroesOfEgypt.Players
{
    /// <summary>
    /// Spawns Zain (player 1) and Nour (player 2) and splits the screen.
    ///  - 1 gamepad or none: Player 1 = Zain on keyboard &amp; mouse; Nour joins when a gamepad is plugged in
    ///    (or when its South button is pressed).
    ///  - 2 gamepads: each hero gets a gamepad (keyboard also controls Zain).
    /// Each hero prefab needs: PlayerInput (HeroControls actions), HeroController, and a camera
    /// (assigned to HeroController.cameraTransform) with ThirdPersonCamera.
    /// </summary>
    public class HeroJoinManager : MonoBehaviour
    {
        public static HeroJoinManager Instance { get; private set; }

        public GameObject zainPrefab;
        public GameObject nourPrefab;
        public Transform zainSpawn;
        public Transform nourSpawn;
        [Tooltip("Side-by-side (vertical line) looks better for driving; top/bottom shows more width.")]
        public bool sideBySide = true;
        public bool spawnNourOnStartIfGamepad = true;

        readonly List<PlayerInput> _players = new List<PlayerInput>();
        public IReadOnlyList<PlayerInput> Players => _players;

        void Awake() { Instance = this; }
        void OnDestroy() { if (Instance == this) Instance = null; InputSystem.onDeviceChange -= OnDeviceChange; }

        void Start()
        {
            var pads = Gamepad.all.ToList();
            if (pads.Count >= 2)
            {
                Join(0, "Gamepad", pads[0]);
                Join(1, "Gamepad", pads[1]);
            }
            else
            {
                Join(0, "Keyboard&Mouse", Keyboard.current, Mouse.current);
                if (pads.Count == 1 && spawnNourOnStartIfGamepad) Join(1, "Gamepad", pads[0]);
            }
            InputSystem.onDeviceChange += OnDeviceChange;
            LayoutCameras();
        }

        void Update()
        {
            // a free gamepad pressing South joins as Nour
            if (_players.Count >= 2) return;
            foreach (var pad in Gamepad.all)
            {
                if (pad.buttonSouth.wasPressedThisFrame && !IsPaired(pad) && !HeroesOfEgypt.UI.PauseMenu.IsPaused)
                {
                    Join(1, "Gamepad", pad);
                    LayoutCameras();
                    return;
                }
            }
        }

        void OnDeviceChange(InputDevice device, InputDeviceChange change)
        {
            if (change == InputDeviceChange.Added && device is Gamepad pad && _players.Count < 2 && !IsPaired(pad))
            {
                Join(1, "Gamepad", pad);
                LayoutCameras();
            }
        }

        bool IsPaired(InputDevice d) => _players.Any(p => p && p.user.pairedDevices.Contains(d));

        PlayerInput Join(int index, string scheme, params InputDevice[] devices)
        {
            // player 1 plays the hero picked on the title screen, player 2 the other one. The story's roles stay by
            // player: player 1 is the lead (HeroId.Zain in the story code), player 2 the teammate; StoryText mirrors the
            // names and wording when Nour leads.
            bool nourLeads = HeroesOfEgypt.UI.GameSettings.PlayerHero == HeroId.Nour;
            var prefab = (index == 0) != nourLeads ? zainPrefab : nourPrefab;
            if (!prefab) { Debug.LogError($"[HeroJoinManager] Missing prefab for player {index}"); return null; }
            devices = devices.Where(d => d != null).ToArray();
            var pi = PlayerInput.Instantiate(prefab, playerIndex: index, controlScheme: scheme,
                                             splitScreenIndex: index, pairWithDevices: devices);
            var stats = pi.GetComponent<HeroStats>();
            if (stats) stats.hero = index == 0 ? HeroId.Zain : HeroId.Nour;
            var ctrl = pi.GetComponent<HeroController>();
            if (ctrl) ctrl.Teleport(GetSpawn(index)); else pi.transform.position = GetSpawn(index);
            // only one audio listener in the scene
            var listener = pi.GetComponentInChildren<AudioListener>(true);
            if (listener) listener.enabled = index == 0;
            _players.Add(pi);
            Debug.Log($"[HeroJoinManager] {(stats ? stats.displayName : "hero " + index)} joined with {scheme} (story role {(index == 0 ? "lead" : "teammate")})");
            return pi;
        }

        public Vector3 GetSpawn(int index)
        {
            var t = index == 0 ? zainSpawn : nourSpawn;
            return t ? t.position : new Vector3(index * 2f, 2f, 0f);
        }

        void LayoutCameras()
        {
            int n = _players.Count;
            for (int i = 0; i < n; i++)
            {
                var cam = _players[i].GetComponentInChildren<Camera>(true);
                var ctrl = _players[i].GetComponent<HeroController>();
                if (!cam && ctrl && ctrl.cameraTransform) cam = ctrl.cameraTransform.GetComponent<Camera>();
                if (!cam) continue;
                if (n == 1) cam.rect = new Rect(0f, 0f, 1f, 1f);
                else if (sideBySide) cam.rect = new Rect(i * 0.5f, 0f, 0.5f, 1f);
                else cam.rect = new Rect(0f, i == 0 ? 0.5f : 0f, 1f, 0.5f);
            }
        }
    }
}
