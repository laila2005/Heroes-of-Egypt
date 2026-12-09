using System.Collections;
using HeroesOfEgypt.Core;
using UnityEngine;
using UnityEngine.Events;

namespace HeroesOfEgypt.Seasons
{
    /// <summary>
    /// The Ramadan Iftar moment: at Maghrib the Citadel cannon fires, then the Adhan plays and the city goes quiet.
    /// Put it on an object at the Citadel with the cannon AudioSource (3D, long range) and optional smoke particles.
    /// </summary>
    public class IftarCannon : MonoBehaviour
    {
        [SerializeField] AudioSource cannonSound;
        [SerializeField] AudioSource adhanSound;
        [SerializeField] ParticleSystem smoke;
        [SerializeField] float adhanDelaySeconds = 2.5f;
        [Tooltip("Fire every Maghrib even outside Ramadan (for testing).")]
        [SerializeField] bool alwaysFire;

        public UnityEvent onIftar;

        void Start()
        {
            if (GameClock.Instance != null) GameClock.Instance.onMaghrib.AddListener(OnMaghrib);
        }

        void OnDestroy()
        {
            if (GameClock.Instance != null) GameClock.Instance.onMaghrib.RemoveListener(OnMaghrib);
        }

        void OnMaghrib()
        {
            bool ramadan = SeasonManager.Instance != null && SeasonManager.Instance.IsRamadan;
            if (ramadan || alwaysFire) StartCoroutine(FireSequence());
        }

        [ContextMenu("Fire now")]
        public void FireNow() => StartCoroutine(FireSequence());

        IEnumerator FireSequence()
        {
            if (cannonSound != null) cannonSound.Play();
            if (smoke != null) smoke.Play();
            onIftar?.Invoke();
            yield return new WaitForSeconds(adhanDelaySeconds);
            if (adhanSound != null) adhanSound.Play();
        }
    }
}
