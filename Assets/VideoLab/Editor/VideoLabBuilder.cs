using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UdonSharpEditor;
using UnityEditor;
using UnityEditor.Events;
using UnityEngine;
using UnityEngine.UI;
using VRC.SDK3.Components;
using VRC.SDK3.Video.Components.Base;
using VRC.SDKBase;
using VRC.Udon;
using Object = UnityEngine.Object;

public class VideoLabBuilder : EditorWindow
{
    public const string Local = "http://127.0.0.1:8765/";
    private const string Prefabs = "Packages/com.vrchat.worlds/Samples/UdonExampleScene/Prefabs/VideoPlayers/";
    private const string RootName = "VRCVC";
    public const string Pages = "https://x3ps.github.io/vrchat-video-compatibility/media/";
    private const string CatalogPath = "catalog/hosting.json";
    private static readonly string[] Groups = { "trusted", "regional", "community" };
    private string address = Pages;
    private Vector2 scroll;
    private Catalog catalog;
    private string message;
    private bool unsaved;

    [Serializable] private class Catalog { public string revision, whitelist; public string[] experimental; public Host[] hosts; }
    [Serializable] private class Host { public string id, name, group, domains, kind, url, source; }
    private static Catalog ReadCatalog() => JsonUtility.FromJson<Catalog>(File.ReadAllText(CatalogPath));

    [Serializable] private class Suite { public string suite; public Entry[] tests; }
    [Serializable] private class Entry { public string id, path; }

    [MenuItem("Tools/VRCVC/Configure")]
    private static void Configure()
    {
        var window = GetWindow<VideoLabBuilder>(RootName);
        if (!window.unsaved) window.catalog = ReadCatalog();
        var existing = GameObject.Find(RootName)?.GetComponent<VideoLabController>();
        if (existing && existing.urls != null && existing.urls.Length > 0)
            window.address = new Uri(new Uri(existing.urls[0].Get()), ".").AbsoluteUri;
    }

    private void OnGUI()
    {
        EditorGUILayout.LabelField("Video directory URL (not the manifest)");
        address = EditorGUILayout.TextField(address);
        if (GUILayout.Button("Use GitHub Pages")) address = Pages;
        if (GUILayout.Button("Use localhost")) address = Local;
        EditorGUILayout.HelpBox("The catalog and saved scene are PUBLIC. No credentials, signed links or private sessions. Empty = not configured. For R2/Bunny custom domains, list the domain in hosting.json first. HTTP only for local PC testing.", MessageType.Warning);
        catalog ??= ReadCatalog();
        scroll = EditorGUILayout.BeginScrollView(scroll);
        EditorGUI.BeginChangeCheck();
        foreach (var group in Groups)
        {
            EditorGUILayout.LabelField(group.ToUpperInvariant(), EditorStyles.boldLabel);
            foreach (var h in catalog.hosts.Where(h => h.group == group))
            {
                string tag = catalog.experimental.Contains(h.id) ? "   /   Experimental" : "";
                EditorGUILayout.LabelField($"{h.name}{tag}   /   {h.kind}   /   {h.domains}", EditorStyles.wordWrappedLabel);
                h.url = EditorGUILayout.TextField(h.url);
            }
        }
        if (EditorGUI.EndChangeCheck()) { unsaved = true; message = null; }
        EditorGUILayout.EndScrollView();
        try
        {
            if (GUILayout.Button("Save hosting URLs"))
            {
                Validate(catalog, "save");
                unsaved = false;
                message = "Saved. Rebuild to update the scene.";
            }
            using (new EditorGUI.DisabledScope(unsaved))
                if (GUILayout.Button("Build / replace " + RootName))
                {
                    Build(address);
                    message = "Built. Save the scene to keep it.";
                }
        }
        catch (Exception ex) { message = ex.Message; }
        if (!string.IsNullOrEmpty(message)) EditorGUILayout.HelpBox(message, MessageType.Info);
    }

    // One offline validator for Editor and CI, including exact matrix membership and file hashes.
    private static int[] Validate(Catalog data, string action)
    {
        var start = new System.Diagnostics.ProcessStartInfo(
            Application.platform == RuntimePlatform.WindowsEditor ? "python" : "python3",
            "-X utf8 tools/hosting.py " + action)
        {
            UseShellExecute = false, RedirectStandardOutput = true, RedirectStandardError = true,
            CreateNoWindow = true, RedirectStandardInput = true
        };
        using var process = System.Diagnostics.Process.Start(start);
        using (var stream = process.StandardInput.BaseStream)
        {
            byte[] json = System.Text.Encoding.UTF8.GetBytes(JsonUtility.ToJson(data));
            stream.Write(json, 0, json.Length);
        }
        string output = process.StandardOutput.ReadToEnd();
        string error = process.StandardError.ReadToEnd();
        process.WaitForExit();
        if (process.ExitCode != 0) throw new InvalidOperationException(error);
        return output.Trim().Split(' ').Select(int.Parse).ToArray();
    }

    public static void Build(string address)
    {
        if (EditorApplication.isPlayingOrWillChangePlaymode) throw new InvalidOperationException("Exit Play Mode first.");
        var location = new Uri(address.Trim().TrimEnd('/') + "/", UriKind.Absolute);
        if ((location.Scheme != "https" && !(location.Scheme == "http" && location.IsLoopback)) ||
            location.Query != "" || location.Fragment != "" || location.UserInfo != "")
            throw new ArgumentException("Use an HTTPS directory or HTTP on localhost.");
        var data = ReadCatalog();
        var smoke = Validate(data, "build");
        var suite = JsonUtility.FromJson<Suite>(File.ReadAllText("generated/matrix/manifest.json"));
        if (suite.suite != "matrix" || suite.tests.Length == 0) throw new InvalidDataException("Invalid matrix");
        var clips = suite.tests;
        var hosts = data.hosts;
        var previous = GameObject.Find(RootName);
        if (previous && !previous.GetComponent<VideoLabController>())
            throw new InvalidOperationException($"Another object is named {RootName}.");
        var root = new GameObject(RootName);
        try
        {
            root.transform.position = previous ? previous.transform.position : new Vector3(0, 1.55f, 1.1f);
            if (previous) root.transform.rotation = previous.transform.rotation;
            var lab = root.AddUdonSharpComponent<VideoLabController>();
            lab.codecCount = clips.Length;
            lab.ids = clips.Select(t => t.id).Concat(hosts.Select(h => h.id)).ToArray();
            lab.names = clips.Select(t => t.id).Concat(hosts.Select(h => h.name)).ToArray();
            lab.kinds = clips.Select(t => "codec").Concat(hosts.Select(h => h.kind)).ToArray();
            lab.experimental = lab.ids.Select(id => data.experimental.Contains(id)).ToArray();
            lab.groups = clips.Select(t => -1).Concat(hosts.Select(h => Array.IndexOf(Groups, h.group))).ToArray();
            lab.domains = clips.Select(t => location.Authority).Concat(hosts.Select(h =>
                h.url == "" ? h.domains : new Uri(h.url).Host)).ToArray();
            lab.urls = clips.Select(t => new VRCUrl(new Uri(location, Uri.EscapeDataString(Path.GetFileName(t.path))).AbsoluteUri))
                .Concat(hosts.Select(h => h.url == "" ? VRCUrl.Empty : new VRCUrl(h.url))).ToArray();
            lab.smoke = smoke;
            lab.players = new BaseVRCVideoPlayer[2];
            lab.screens = new GameObject[2];
            AddPlayer(lab, 0, "AVPro");
            AddPlayer(lab, 1, "Unity");
            var panel = new Panel(lab);
            panel.Draw(location.Authority);
            foreach (var behaviour in root.GetComponentsInChildren<UdonBehaviour>(true))
                if (!behaviour.programSource) throw new InvalidOperationException("Missing Udon program: " + behaviour.name);
            EditorUtility.SetDirty(lab);
        }
        catch
        {
            Object.DestroyImmediate(root);
            throw;
        }
        Undo.IncrementCurrentGroup();
        Undo.SetCurrentGroupName("Build " + RootName);
        if (previous) Undo.DestroyObjectImmediate(previous);
        Undo.RegisterCreatedObjectUndo(root, "Build " + RootName);
        Selection.activeGameObject = root;
    }

    private static void AddPlayer(VideoLabController lab, int index, string engine)
    {
        // Keep the SDK's renderer, speaker and material wiring, not its synchronized graph.
        var prefab = AssetDatabase.LoadAssetAtPath<GameObject>(Prefabs + $"UdonSyncPlayer ({engine}).prefab");
        var go = Instantiate(prefab, lab.transform);
        go.name = engine;
        go.transform.SetLocalPositionAndRotation(Vector3.zero, Quaternion.identity);
        var canvas = go.GetComponentInChildren<Canvas>();
        if (index == 1)
        {
            lab.input = canvas.GetComponentInChildren<VRCUrlInputField>();
            lab.input.transform.SetParent(lab.transform, false);
            UnityEventTools.RemovePersistentListener(lab.input.onEndEdit, 0);
        }
        DestroyImmediate(canvas.gameObject);
        DestroyImmediate(go.GetComponent<UdonBehaviour>());
        var player = go.GetComponent<BaseVRCVideoPlayer>();
        var settings = new SerializedObject(player);
        settings.FindProperty("maximumResolution").intValue = 1080;
        settings.ApplyModifiedPropertiesWithoutUndo();
        lab.players[index] = player;
        var relay = go.AddUdonSharpComponent<VideoLabEvents>();
        relay.lab = lab;
        relay.backend = index;
        var screen = go.GetComponentInChildren<MeshRenderer>().gameObject;
        screen.transform.localPosition = new Vector3(-0.856f, 0, -0.02f);
        screen.transform.localScale = new Vector3(3.328f, 1.872f, 1);
        screen.SetActive(false);
        lab.screens[index] = screen;
        var audio = go.GetComponentInChildren<AudioSource>();
        audio.spatialBlend = 0;
        audio.volume = 0.65f;
        var spatial = audio.GetComponent<VRCSpatialAudioSource>();
        spatial.EnableSpatialization = false;
        spatial.Gain = 0;
    }

    private class Panel
    {
        private readonly VideoLabController lab;
        private readonly UdonBehaviour receiver;
        private readonly RectTransform canvas;
        private readonly Font font;
        private readonly List<Button> idle = new List<Button>();
        private readonly List<Text> captions = new List<Text>();
        private readonly List<string> en = new List<string>(), ru = new List<string>();
        private RectTransform parent;
        private const string Ink = "E9F1FB", Muted = "A4B8CF", Mint = "65E4C4", Slate = "253950";
        private static Color Tint(string hex) { ColorUtility.TryParseHtmlString("#" + hex, out var color); return color; }

        public Panel(VideoLabController controller)
        {
            lab = controller;
            receiver = UdonSharpEditorUtility.GetBackingUdonBehaviour(lab);
            font = lab.input.textComponent.font;
            canvas = new GameObject("Console", typeof(RectTransform), typeof(Canvas), typeof(GraphicRaycaster), typeof(VRCUiShape)).GetComponent<RectTransform>();
            canvas.SetParent(lab.transform, false);
            canvas.GetComponent<Canvas>().renderMode = RenderMode.WorldSpace;
            canvas.sizeDelta = new Vector2(2600, 1080);
            canvas.localScale = Vector3.one * 0.002f;
            parent = canvas;
            if (!font.HasCharacter('Я') || !font.HasCharacter('ё')) throw new InvalidOperationException("Missing Cyrillic glyphs");
        }

        private RectTransform Place(RectTransform rect, int x, int y, int w, int h)
        {
            rect.SetParent(parent, false);
            rect.anchorMin = rect.anchorMax = new Vector2(0, 1);
            rect.pivot = new Vector2(0, 1);
            rect.sizeDelta = new Vector2(w, h);
            rect.anchoredPosition3D = new Vector3(x, -y, 0);
            rect.localScale = Vector3.one;
            rect.localRotation = Quaternion.identity;
            return rect;
        }

        private Image Box(string name, int x, int y, int w, int h, string color)
        {
            var image = Place(new GameObject(name, typeof(RectTransform)).GetComponent<RectTransform>(), x, y, w, h).gameObject.AddComponent<Image>();
            image.color = Tint(color);
            image.raycastTarget = false;
            return image;
        }

        private Text Label(string content, int x, int y, int w, int h, int size, string color, bool center = false)
        {
            var text = Place(new GameObject(content, typeof(RectTransform)).GetComponent<RectTransform>(), x, y, w, h).gameObject.AddComponent<Text>();
            text.font = font;
            text.fontSize = size;
            text.color = Tint(color);
            text.text = content;
            text.supportRichText = false;
            text.alignment = center ? TextAnchor.MiddleCenter : TextAnchor.MiddleLeft;
            text.raycastTarget = false;
            text.resizeTextForBestFit = true;
            text.resizeTextMinSize = 20;
            text.resizeTextMaxSize = size;
            return text;
        }

        private void Translate(Text text, string english, string russian)
        {
            text.text = english;
            captions.Add(text);
            en.Add(english);
            ru.Add(russian);
        }

        private void Note(string english, string russian, int y, int height = 54, string color = Mint)
        {
            Translate(Label(english, 1780, y, 780, height, 29, color), english, russian);
        }

        private Button Key(string title, string translation, string action, int x, int y, int w,
            string fill = Slate, bool idleOnly = true, int height = 74)
        {
            var image = Box(action, x, y, w, height, fill);
            image.raycastTarget = true;
            var button = image.gameObject.AddComponent<Button>();
            button.targetGraphic = image;
            button.navigation = new Navigation { mode = Navigation.Mode.None };
            var colors = button.colors;
            colors.highlightedColor = new Color(1.35f, 1.35f, 1.35f);
            colors.pressedColor = new Color(0.65f, 0.8f, 0.9f);
            button.colors = colors;
            var caption = Label(title, x + 6, y, w - 12, height, 31, fill == Mint ? "081924" : Ink, true);
            caption.transform.SetParent(image.transform, true);
            if (translation != null) Translate(caption, title, translation);
            UnityEventTools.AddStringPersistentListener(button.onClick, receiver.SendCustomEvent, action);
            if (idleOnly) idle.Add(button);
            return button;
        }

        private void Page(int index, string title, string translation, string action)
        {
            parent = canvas;
            lab.tabs[index] = Key(title, translation, action, 1780 + 198 * index, 30, 186, "30547C", false);
            var rect = Place(new GameObject(title, typeof(RectTransform)).GetComponent<RectTransform>(), 0, 0, 2600, 1080);
            parent = rect;
            lab.pages[index] = rect.gameObject;
        }

        private void Controls(int index, int y)
        {
            Key("Prev", "Назад", "_Prev", 1780, y, 160);
            Key("Next", "Далее", "_Next", 1952, y, 160);
            lab.engines[index] = Key("AVPro", null, "_Engine", 2124, y, 206, "30547C").GetComponentInChildren<Text>();
            var play = Key("Play", "Запуск", "_Play", 2342, y, 218, Mint);
            if (index == 1) lab.hostPlay = play;
        }

        public void Draw(string host)
        {
            Box("Wall", 0, 0, 2600, 1080, "111E2E");
            Box("Viewport", 40, 72, 1664, 936, "060D16");
            const string wordmark = "<b>VRC<color=#" + Mint + ">VC</color></b>";
            var header = Label("Header", 40, 4, 920, 64, 32, Ink);
            header.supportRichText = true;
            header.text = wordmark + "    /    1080p     25 FPS";
            Label(host, 960, 4, 530, 64, 30, Muted);
            Key("RU / EN", null, "_Language", 1500, 4, 204, "30547C", false, 62);
            var title = Label("Title", 40, 425, 1664, 125, 92, Ink, true);
            title.supportRichText = true;
            title.text = wordmark + " — Video Compatibility";
            Translate(Label("Hint", 40, 560, 1664, 70, 42, Muted, true),
                "Select a clip or run both players", "Выберите ролик или запустите оба плеера");
            lab.progress = Label("Local session", 40, 1010, 1664, 66, 34, Ink);
            Box("Divider", 1740, 40, 2, 1000, Slate);
            lab.pages = new GameObject[4];
            lab.tabs = new Button[4];
            lab.engines = new Text[2];

            Page(0, "Codecs", "Кодеки", "_Codecs");
            Note("01    /    SINGLE CLIP", "01    /    ОДИН РОЛИК", 117);
            lab.selection = Label(lab.ids[0], 1780, 170, 780, 78, 51, Ink);
            Controls(0, 254);
            Note("02    /    BOTH PLAYERS", "02    /    ОБА ПЛЕЕРА", 348);
            Key("Smoke  ·  " + lab.smoke.Length * 2, "Кратко  ·  " + lab.smoke.Length * 2, "_Smoke", 1780, 407, 384);
            Key("Matrix  ·  " + lab.codecCount * 2, "Матрица  ·  " + lab.codecCount * 2, "_Matrix", 2176, 407, 384);
            Note("03    /    MANUAL URL · NOT EXPORTED", "03    /    СВОЙ URL · БЕЗ ЭКСПОРТА", 505);
            var input = lab.input;
            Place((RectTransform)input.transform, 1780, 566, 560, 74);
            input.navigation = new Navigation { mode = Navigation.Mode.None };
            input.textComponent.fontSize = 30;
            var hint = (Text)input.placeholder;
            Translate(hint, "Paste video URL", "Вставьте URL видео");
            hint.fontSize = 30;
            Key("Play URL", "Запуск URL", "_Direct", 2352, 566, 208);

            Page(1, "Hosting", "Хостинги", "_Hosting");
            Note("GROUP    /    PRESS TO CHANGE", "ГРУППА    /    НАЖМИТЕ ДЛЯ СМЕНЫ", 116);
            lab.groupLabel = Key("Trusted", null, "_Group", 1780, 172, 780).GetComponentInChildren<Text>();
            lab.hosting = Label("Hosting", 1780, 250, 780, 177, 32, Ink);
            Controls(1, 434);
            lab.runGroup = Key("Run", null, "_RunGroup", 1780, 526, 780);
            lab.runLabel = lab.runGroup.GetComponentInChildren<Text>();
            Note("External requests · both players, live AVPro only", "Внешние запросы · эфир только через AVPro", 606, 62, Muted);

            Page(2, "Results", "Результаты", "_Results");
            lab.summary = Label("Summary", 1780, 108, 780, 52, 29, Mint);
            lab.rows = new Text[4];
            for (int i = 0; i < lab.rows.Length; i++)
                lab.rows[i] = Key("Result", null, "_Row" + i, 1780, 164 + i * 100, 780, Slate, true, 92).GetComponentInChildren<Text>();
            Key("Prev", "Назад", "_Prev", 1780, 572, 180);
            Key("Next", "Далее", "_Next", 1972, 572, 180);
            lab.revisit = Key("Open selected", "К выбранному", "_Revisit", 2164, 572, 396, Mint);

            Page(3, "Diagnostics", "Диагностика", "_Diagnostics");
            lab.diagnostics = Label("Diagnostics", 1780, 122, 780, 208, 34, Ink);
            Note("Outside the allowlist: Allow Untrusted URLs. Public / Group Public also require the world's Video Player Allowed Domains.",
                "Вне списка: Allow Untrusted URLs. В Public / Group Public также нужны Video Player Allowed Domains мира.", 330, 116, Muted);
            Note("PC: --enable-udon-debug-logging\\nExport the output log with tools/report.py. Never share raw logs.",
                "ПК: --enable-udon-debug-logging\\nЭкспорт из лога: tools/report.py. Не публикуйте исходный лог.", 450, 116, Muted);
            Key("Write results to log", "Вывести итоги в лог", "_Export", 1780, 580, 780, Mint);
            for (int i = 1; i < lab.pages.Length; i++) lab.pages[i].SetActive(false);

            parent = canvas;
            Box("Line", 1780, 680, 780, 2, Slate);
            Note("RESULT    /    LOCAL ONLY", "РЕЗУЛЬТАТ    /    ТОЛЬКО ЛОКАЛЬНО", 691);
            lab.status = Label("Not tested", 1780, 748, 780, 82, 44, Ink);
            lab.markPicture = Key("Picture: ?", null, "_Picture", 1780, 842, 278, Slate, false);
            lab.picture = lab.markPicture.GetComponentInChildren<Text>();
            lab.markSound = Key("Sound: ?", null, "_Sound", 2070, 842, 278, Slate, false);
            lab.sound = lab.markSound.GetComponentInChildren<Text>();
            lab.stop = Key("Stop", "Стоп", "_Stop", 2360, 842, 200, "8B344A", false);
            Note("Picture / sound:   ?   /   Yes   /   No   /   —   N/A", "Видео / звук:   ?   /   Да   /   Нет   /   —   неприменимо", 937, 74, Muted);
            lab.idleButtons = idle.ToArray();
            lab.captions = captions.ToArray();
            lab.english = en.ToArray();
            lab.russian = ru.ToArray();
        }
    }
}
