using HeroesOfEgypt.AI;
using HeroesOfEgypt.Players;
using UnityEngine;

namespace HeroesOfEgypt.Story
{
    /// <summary>
    /// Story-side helpers around the conversation panel (AI.DialogueUI): who is talking to whom right now, and closing the
    /// panel from a cutscene. DialogueUI has no public Close, so <see cref="ForceClose"/> opens the panel on an invisible
    /// placeholder (which closes the real conversation properly), removes it, and gives the hero their controls back.
    /// </summary>
    public static class StoryDialogue
    {
        public static ITalkable CurrentNpc { get; private set; }
        public static HeroController CurrentHero { get; private set; }

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Hook()
        {
            DialogueUI.Opened -= OnOpened; DialogueUI.Opened += OnOpened;
            DialogueUI.Closed -= OnClosed; DialogueUI.Closed += OnClosed;
        }

        static void OnOpened(ITalkable npc, HeroController hero)
        {
            if (npc is Placeholder) { CurrentNpc = null; return; }
            CurrentNpc = npc; CurrentHero = hero;
        }

        static void OnClosed(ITalkable npc)
        {
            if (ReferenceEquals(npc, CurrentNpc)) { CurrentNpc = null; }
        }

        public static bool IsTalkingTo(ITalkable npc) => DialogueUI.IsOpen && ReferenceEquals(CurrentNpc, npc);

        public static void ForceClose()
        {
            if (!DialogueUI.IsOpen) { CurrentNpc = null; return; }
            var hero = CurrentHero;
            if (hero == null) return;
            var go = new GameObject("_DialogueClose");
            var p = go.AddComponent<Placeholder>();
            DialogueUI.Open(p, hero);
            Object.Destroy(go);
            hero.InputLocked = false;
            CurrentNpc = null;
        }

        class Placeholder : MonoBehaviour, ITalkable
        {
            public string DisplayName => "";
            public string Role => "";
            public NpcDialogueClient Talk => null;
            public string OpeningLine => " ";
            public string[] QuickLines => new string[0];
            public void FaceWhileTalking(Vector3 heroPos) { }
            public void EndTalk() { }
        }
    }
}
