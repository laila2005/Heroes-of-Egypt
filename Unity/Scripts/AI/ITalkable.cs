using UnityEngine;

namespace HeroesOfEgypt.AI
{
    /// <summary>
    /// Anyone the heroes can have a conversation with in the DialogueUI: street pedestrians, story characters
    /// (the lantern maker, the witness, Zain's family), SUTech professors.
    /// </summary>
    public interface ITalkable
    {
        string DisplayName { get; }
        string Role { get; }
        NpcDialogueClient Talk { get; }
        Transform transform { get; }
        /// <summary>Scripted first line; null = ask the dialogue server / fallback lines for a greeting.</summary>
        string OpeningLine { get; }
        /// <summary>Quick replies shown as buttons; null = the default street lines.</summary>
        string[] QuickLines { get; }
        void FaceWhileTalking(Vector3 heroPos);
        void EndTalk();
    }
}
