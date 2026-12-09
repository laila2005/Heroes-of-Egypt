using System;
using System.Collections;
using System.Collections.Generic;
using System.Text;
using UnityEngine;
using UnityEngine.Networking;

namespace HeroesOfEgypt.AI
{
    /// <summary>
    /// Talks to the game's OWN dialogue server (not to Claude directly).
    /// Unity -> your server -> Claude. The Claude API key lives only on the server,
    /// never inside the game build, because anyone can extract text from a game.
    ///
    /// Request  POST {serverUrl}/npc/reply  JSON: { npcId, persona, knowledge, language, missionContext, history[], playerMessage }
    /// Response JSON: { reply }
    /// If the server can't be reached, the persona's fallback lines are used so the game always works.
    /// </summary>
    public class NpcDialogueClient : MonoBehaviour
    {
        public NpcPersona persona;
        [Tooltip("Your dialogue server, e.g. http://localhost:8787 during development.")]
        public string serverUrl = "http://localhost:8787";
        [TextArea] public string missionContext = "";
        public float timeoutSeconds = 12f;
        public int maxHistoryTurns = 8;

        [Serializable] class Turn { public string role; public string text; }
        [Serializable] class Request
        {
            public string npcId, persona, knowledge, language, missionContext, playerMessage;
            public Turn[] history;
        }
        [Serializable] class Response { public string reply; }

        readonly List<Turn> _history = new List<Turn>();
        int _fallbackIndex;

        public bool Busy { get; private set; }

        /// <summary>Ask the NPC something. <paramref name="onReply"/> gets the line to show (always called).</summary>
        public void Say(string playerMessage, Action<string> onReply)
        {
            // a message typed while the last reply is still coming waits its turn (it used to be dropped, leaving "...")
            _pending.Enqueue((playerMessage, onReply));
            if (!_draining && isActiveAndEnabled) StartCoroutine(Drain());
        }

        readonly Queue<(string msg, Action<string> reply)> _pending = new Queue<(string, Action<string>)>();
        bool _draining;

        IEnumerator Drain()
        {
            _draining = true;
            while (_pending.Count > 0)
            {
                var (msg, reply) = _pending.Dequeue();
                yield return SayRoutine(msg, reply);
            }
            _draining = false;
        }

        void OnDisable() { _draining = false; _pending.Clear(); Busy = false; }

        IEnumerator SayRoutine(string playerMessage, Action<string> onReply)
        {
            Busy = true;
            var req = new Request
            {
                npcId = persona ? persona.npcId : name,
                persona = HeroesOfEgypt.Story.StoryText.Mirror(persona ? persona.personality : ""),
                knowledge = HeroesOfEgypt.Story.StoryText.Mirror(persona ? persona.knowledge : ""),
                language = persona ? persona.preferredLanguage.ToString() : "Auto",
                missionContext = HeroesOfEgypt.Story.StoryText.Mirror(missionContext),
                playerMessage = playerMessage,
                history = _history.ToArray(),
            };
            string json = JsonUtility.ToJson(req);

            string reply = null;
            using (var www = new UnityWebRequest(serverUrl.TrimEnd('/') + "/npc/reply", UnityWebRequest.kHttpVerbPOST))
            {
                www.uploadHandler = new UploadHandlerRaw(Encoding.UTF8.GetBytes(json));
                www.downloadHandler = new DownloadHandlerBuffer();
                www.SetRequestHeader("Content-Type", "application/json; charset=utf-8");
                www.timeout = Mathf.CeilToInt(timeoutSeconds);
                yield return www.SendWebRequest();

                if (www.result == UnityWebRequest.Result.Success)
                {
                    try { reply = JsonUtility.FromJson<Response>(www.downloadHandler.text)?.reply; }
                    catch (ArgumentException) { reply = null; }
                }
                else
                {
                    Debug.LogWarning($"[NpcDialogue] {persona?.npcId}: server unavailable ({www.error}) - using fallback line.");
                }
            }

            if (string.IsNullOrWhiteSpace(reply)) reply = HeroesOfEgypt.Story.StoryText.Mirror(NextFallback());      // authored lines; the server's own replies already know who is who

            _history.Add(new Turn { role = "player", text = playerMessage });
            _history.Add(new Turn { role = "npc", text = reply });
            while (_history.Count > maxHistoryTurns * 2) _history.RemoveAt(0);

            Busy = false;
            onReply?.Invoke(reply);
        }

        string NextFallback()
        {
            if (persona == null || persona.fallbackLines == null || persona.fallbackLines.Length == 0) return "...";
            string line = persona.fallbackLines[_fallbackIndex % persona.fallbackLines.Length];
            _fallbackIndex++;
            return line;
        }

        public void ClearHistory() => _history.Clear();
    }
}
