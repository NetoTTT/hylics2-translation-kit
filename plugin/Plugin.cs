using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;
using BepInEx;
using HarmonyLib;
using ORKFramework.UI;

namespace Hylics2Translation
{
    [BepInPlugin("hylics2.translation", "Hylics 2 Translation", "1.0.0")]
    public class Plugin : BaseUnityPlugin
    {
        static readonly Dictionary<string, string> Exact = new Dictionary<string, string>();
        static readonly Dictionary<string, string> ExactUpper = new Dictionary<string, string>();
        static readonly List<KeyValuePair<Regex, string>> Patterns = new List<KeyValuePair<Regex, string>>();
        static readonly HashSet<string> Seen = new HashSet<string>();
        static StreamWriter missLog;
        static string baseDir;

        void Awake()
        {
            baseDir = Path.GetDirectoryName(Info.Location);
            var file = Path.Combine(baseDir, "translation.txt");
            if (File.Exists(file)) Load(file);
            else Logger.LogWarning("translation.txt not found in " + baseDir);
            missLog = new StreamWriter(Path.Combine(baseDir, "untranslated.txt"), false, new UTF8Encoding(false)) { AutoFlush = true };

            var h = new Harmony("hylics2.translation");
            h.PatchAll(typeof(MultiContentPatch));
            h.PatchAll(typeof(ContentPanelPatch));
            h.PatchAll(typeof(MainMenuBoxPatch));
            h.PatchAll(typeof(ChoiceButtonPatch));
            h.PatchAll(typeof(ChoiceIconPatch));
            h.PatchAll(typeof(UGuiTextPatch));
            Logger.LogInfo($"Translation loaded: {Exact.Count} exact, {Patterns.Count} patterns");

            var texDir = Path.Combine(baseDir, "textures");
            if (Directory.Exists(texDir))
                foreach (var f in Directory.GetFiles(texDir, "*.png"))
                    Textures[Path.GetFileNameWithoutExtension(f)] = File.ReadAllBytes(f);
            UnityEngine.SceneManagement.SceneManager.sceneLoaded += (s, m) => OnSceneLoaded();

            if (ConsumeTrigger("run_layout_test")) StartCoroutine(AutoLayoutTest());
            if (ConsumeTrigger("run_variables_test")) StartCoroutine(AutoVariablesTest());
        }

        static bool ConsumeTrigger(string name)
        {
            var path = Path.Combine(baseDir, name);
            if (!File.Exists(path)) return false;
            File.Delete(path);
            return true;
        }

        static readonly Dictionary<string, byte[]> Textures = new Dictionary<string, byte[]>();
        static readonly HashSet<int> Replaced = new HashSet<int>();
        static readonly Dictionary<int, UnityEngine.Sprite> FullRects = new Dictionary<int, UnityEngine.Sprite>();
        const string FullRectSuffix = "_translated";

        static void LoadImage(UnityEngine.Texture2D tex, byte[] png)
        {
            var m = typeof(UnityEngine.Texture2D).GetMethod("LoadImage", new[] { typeof(byte[]) });
            if (m != null) { m.Invoke(tex, new object[] { png }); return; }
            typeof(UnityEngine.Texture2D).Assembly.GetType("UnityEngine.ImageConversion")
                .GetMethod("LoadImage", new[] { typeof(UnityEngine.Texture2D), typeof(byte[]) })
                .Invoke(null, new object[] { tex, png });
        }

        static void TranslateStaticTexts()
        {
            foreach (var t in UnityEngine.Resources.FindObjectsOfTypeAll<UnityEngine.UI.Text>())
                if (t != null && !string.IsNullOrEmpty(t.text) && Exact.TryGetValue(t.text, out var tr))
                    t.text = tr;
        }

        void OnSceneLoaded()
        {
            TranslateStaticTexts();
            if (Textures.Count == 0) return;
            foreach (var t in UnityEngine.Resources.FindObjectsOfTypeAll<UnityEngine.Texture2D>())
            {
                if (!Textures.TryGetValue(t.name, out var png) || !Replaced.Add(t.GetInstanceID())) continue;
                LoadImage(t, png);
                Logger.LogInfo("Texture replaced: " + t.name);
            }
            foreach (var r in UnityEngine.Resources.FindObjectsOfTypeAll<UnityEngine.SpriteRenderer>())
                if (NeedsFullRect(r.sprite)) r.sprite = FullRect(r.sprite);
            foreach (var img in UnityEngine.Resources.FindObjectsOfTypeAll<UnityEngine.UI.Image>())
                if (NeedsFullRect(img.sprite)) img.sprite = FullRect(img.sprite);
        }

        static bool NeedsFullRect(UnityEngine.Sprite sp) =>
            sp != null && sp.texture != null && Textures.ContainsKey(sp.texture.name) && !sp.name.EndsWith(FullRectSuffix);

        static UnityEngine.Sprite FullRect(UnityEngine.Sprite sp)
        {
            if (FullRects.TryGetValue(sp.GetInstanceID(), out var cached)) return cached;
            var rect = sp.rect;
            var pivot = new UnityEngine.Vector2(sp.pivot.x / rect.width, sp.pivot.y / rect.height);
            var n = UnityEngine.Sprite.Create(sp.texture, rect, pivot, sp.pixelsPerUnit, 0, UnityEngine.SpriteMeshType.FullRect);
            n.name = sp.name + FullRectSuffix;
            FullRects[sp.GetInstanceID()] = n;
            return n;
        }

        static void Load(string path)
        {
            foreach (var raw in File.ReadAllLines(path, Encoding.UTF8))
            {
                var tab = raw.IndexOf('\t');
                if (tab <= 0 || raw.StartsWith("//")) continue;
                var k = raw.Substring(0, tab);
                var v = Unescape(raw.Substring(tab + 1));
                if (v.Length == 0) continue;
                if (k.StartsWith("r:"))
                    Patterns.Add(new KeyValuePair<Regex, string>(new Regex(k.Substring(2), RegexOptions.Singleline), v));
                else
                    Exact[Unescape(k)] = v;
            }
            foreach (var kv in Exact)
            {
                var up = kv.Key.ToUpperInvariant();
                if (!ExactUpper.ContainsKey(up)) ExactUpper[up] = kv.Value;
            }
        }

        static string Unescape(string s) => s.Replace("\\n", "\n").Replace("\\t", "\t");

        public static string Translate(string text)
        {
            if (string.IsNullOrEmpty(text)) return text;
            if (Exact.TryGetValue(text, out var t)) return t;
            if (text.ToUpperInvariant() == text && ExactUpper.TryGetValue(text, out t)) return t.ToUpperInvariant();
            foreach (var p in Patterns)
            {
                var m = p.Key.Match(text);
                if (!m.Success) continue;
                var res = p.Value;
                for (int i = m.Groups.Count - 1; i >= 1; i--)
                {
                    var g = m.Groups[i].Value;
                    res = res.Replace("$" + i, Exact.TryGetValue(g, out var gt) ? gt : g);
                }
                return res;
            }
            if (Seen.Add(text)) missLog?.WriteLine(text.Replace("\n", "\\n"));
            return text;
        }

        const int DialogueBoxID = 15;
        public static bool Testing;
        public static MultiContent LastContent;
        public static UnityEngine.Rect LastTextBounds;
        public static string LastShown;

        void Update()
        {
            var ctrl = UnityEngine.Input.GetKey(UnityEngine.KeyCode.LeftControl) || UnityEngine.Input.GetKey(UnityEngine.KeyCode.RightControl);
            if (!Testing && ctrl && UnityEngine.Input.GetKeyDown(UnityEngine.KeyCode.F9))
                StartCoroutine(LayoutTest());
        }

        System.Collections.IEnumerator AutoLayoutTest()
        {
            yield return new UnityEngine.WaitForSeconds(20f);
            yield return StartCoroutine(LayoutTest());
            UnityEngine.Application.Quit();
        }

        System.Collections.IEnumerator LayoutTest()
        {
            Testing = true;
            var dir = Path.Combine(baseDir, "test_layout");
            Directory.CreateDirectory(dir);
            var pairs = new List<KeyValuePair<string, string>>(Exact);
            var report = new StreamWriter(Path.Combine(dir, "report.tsv"), false, new UTF8Encoding(false));
            report.WriteLine("idx\tstatus\tlines_original\tlines_translated\tlines_fit\ttranslated\toriginal");
            int bad = 0;
            var lines = new int[2];
            for (int i = 0; i < pairs.Count; i++)
            {
                float boxHeight = 0, lineHeight = 1;
                for (int k = 0; k < 2; k++)
                {
                    LastContent = null;
                    var box = ORKFramework.ORK.GUI.CreateInfoBox(k == 0 ? pairs[i].Key : pairs[i].Value, "", DialogueBoxID, 60f, null, null, UnityEngine.Vector2.zero);
                    box.InitIn();
                    for (int f = 0; f < 30 && LastContent == null; f++) yield return null;
                    var ys = new HashSet<int>();
                    if (LastContent != null)
                        foreach (var l in LastContent.label)
                        {
                            ys.Add((int)l.bounds.y);
                            lineHeight = Math.Max(lineHeight, l.bounds.height);
                        }
                    lines[k] = ys.Count;
                    boxHeight = LastTextBounds.height;
                    if (k == 1 && lines[1] > lines[0] && lines[1] * lineHeight > boxHeight + 1)
                    {
                        bad++;
                        yield return new UnityEngine.WaitForSeconds(0.4f);
                        UnityEngine.ScreenCapture.CaptureScreenshot(Path.Combine(dir, $"{i:0000}.png"));
                        yield return null;
                    }
                    box.SetOutDone();
                    yield return null;
                }
                var fit = (int)(boxHeight / lineHeight);
                var status = lines[1] > lines[0] && lines[1] > fit ? "OVERFLOW" : lines[1] > lines[0] ? "extra_line" : "ok";
                report.WriteLine($"{i}\t{status}\t{lines[0]}\t{lines[1]}\t{fit}\t{pairs[i].Value.Replace("\n", "\\n")}\t{pairs[i].Key.Replace("\n", "\\n")}");
            }
            report.Close();
            Logger.LogInfo($"Layout test: {pairs.Count} texts, {bad} overflowing");
            Testing = false;
        }

        System.Collections.IEnumerator AutoVariablesTest()
        {
            yield return new UnityEngine.WaitForSeconds(20f);
            var dir = Path.Combine(baseDir, "test_variables");
            Directory.CreateDirectory(dir);
            var file = Path.Combine(baseDir, "templates.txt");
            var templates = File.Exists(file) ? File.ReadAllLines(file, Encoding.UTF8) : new string[0];
            var report = new StreamWriter(Path.Combine(dir, "report.tsv"), false, new UTF8Encoding(false));
            report.WriteLine("idx\ttranslated\ttemplate\tresolved_original\tshown");
            for (int i = 0; i < templates.Length; i++)
            {
                var resolved = ORKFramework.TextHelper.ReplaceSpecials(Unescape(templates[i]));
                LastShown = null;
                var box = ORKFramework.ORK.GUI.CreateInfoBox(resolved, "", DialogueBoxID, 60f, null, null, UnityEngine.Vector2.zero);
                box.InitIn();
                for (int f = 0; f < 30 && LastShown == null; f++) yield return null;
                yield return new UnityEngine.WaitForSeconds(2.5f);
                UnityEngine.ScreenCapture.CaptureScreenshot(Path.Combine(dir, $"{i:000}.png"));
                yield return null;
                var ok = LastShown != null && LastShown != resolved;
                report.WriteLine($"{i}\t{(ok ? "yes" : "NO")}\t{templates[i]}\t{resolved.Replace("\n", "\\n")}\t{(LastShown ?? "").Replace("\n", "\\n")}");
                box.SetOutDone();
                yield return null;
            }
            report.Close();
            Logger.LogInfo($"Variables test: {templates.Length} templates");
            UnityEngine.Application.Quit();
        }
    }

    [HarmonyPatch]
    static class MultiContentPatch
    {
        static System.Reflection.MethodBase TargetMethod()
        {
            foreach (var c in typeof(MultiContent).GetConstructors())
                if (c.GetParameters().Length == 13) return c;
            throw new Exception("MultiContent constructor not found");
        }

        static void Prefix(ref string text, ref UnityEngine.Rect textBounds)
        {
            if (Plugin.Testing) return;
            var orig = text;
            text = Plugin.Translate(text);
            if (orig != null && orig.Trim().Length > 0) Plugin.LastShown = text;
            if (orig == null || ReferenceEquals(orig, text) || orig.Length > 24 || orig.IndexOf('\n') >= 0) return;
            if (text.Length > orig.Length)
                textBounds.width *= Math.Min(3f, (float)text.Length / orig.Length);
        }

        static void Postfix(MultiContent __instance, string text, UnityEngine.Rect textBounds)
        {
            if (!Plugin.Testing || string.IsNullOrEmpty(text) || text.Trim().Length == 0) return;
            Plugin.LastContent = __instance;
            Plugin.LastTextBounds = textBounds;
        }
    }

    [HarmonyPatch(typeof(ORKFramework.UIHelper), "CreateContentPanel")]
    static class ContentPanelPatch
    {
        static void Postfix(UnityEngine.GameObject __result)
        {
            var rt = __result?.GetComponent<UnityEngine.RectTransform>();
            if (rt != null) rt.sizeDelta = new UnityEngine.Vector2(rt.sizeDelta.x * 2f, rt.sizeDelta.y);
        }
    }

    [HarmonyPatch(typeof(ORKFramework.GUIBoxesSettings), "Create", typeof(int))]
    static class MainMenuBoxPatch
    {
        const float ShiftLeft = 70f;

        static void Postfix(int index, ORKFramework.GUIBox __result)
        {
            if (__result == null || index != ORKFramework.ORK.MainMenu.menu.guiBoxID) return;
            __result.bounds.x -= ShiftLeft;
        }
    }

    [HarmonyPatch(typeof(ORKFramework.ChoiceContent), "InitContent")]
    static class ChoiceButtonPatch
    {
        public static readonly Dictionary<long, float> TextRight = new Dictionary<long, float>();
        public static long Key(UnityEngine.Rect r) => ((long)Math.Round(r.x) << 32) ^ (long)Math.Round(r.y);

        static void Postfix(ORKFramework.ChoiceContent __instance, ORKFramework.ButtonSettings settings)
        {
            var labels = __instance.contentLabel?.label;
            if (labels == null) return;
            float right = 0f;
            foreach (var l in labels) right = Math.Max(right, l.bounds.x + l.bounds.width);
            TextRight[Key(__instance.buttonBounds)] = right;
            right += settings.padding.z;
            if (right > __instance.buttonBounds.width) __instance.buttonBounds.width = right;
        }
    }

    [HarmonyPatch(typeof(ORKFramework.ChoiceIconSettings), "SetObjectPosition")]
    static class ChoiceIconPatch
    {
        const float Gap = 30f;

        static void Postfix(UnityEngine.RectTransform iconObject, UnityEngine.Rect buttonBounds, UnityEngine.Rect contentBounds)
        {
            if (iconObject == null || !ChoiceButtonPatch.TextRight.TryGetValue(ChoiceButtonPatch.Key(buttonBounds), out var right)) return;
            var minX = contentBounds.x + buttonBounds.x + right + Gap;
            var p = iconObject.anchoredPosition;
            if (p.x < minX) iconObject.anchoredPosition = new UnityEngine.Vector2(minX, p.y);
        }
    }

    [HarmonyPatch(typeof(UnityEngine.UI.Text), "text", MethodType.Setter)]
    static class UGuiTextPatch
    {
        static readonly Dictionary<int, bool> InMapper = new Dictionary<int, bool>();

        static bool InControlMapper(UnityEngine.UI.Text t)
        {
            var id = t.GetInstanceID();
            if (InMapper.TryGetValue(id, out var r)) return r;
            for (var tr = t.transform; tr != null && !r; tr = tr.parent)
                foreach (var c in tr.GetComponents<UnityEngine.MonoBehaviour>())
                    if (c != null && c.GetType().FullName == "Rewired.UI.ControlMapper.ControlMapper") { r = true; break; }
            InMapper[id] = r;
            return r;
        }

        static void Prefix(UnityEngine.UI.Text __instance, ref string value)
        {
            if (string.IsNullOrEmpty(value) || !InControlMapper(__instance)) return;
            value = Plugin.Translate(value);
        }
    }
}
