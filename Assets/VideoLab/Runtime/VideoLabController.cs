using UdonSharp;
using UnityEngine;
using UnityEngine.UI;
using VRC.SDKBase;
using VRC.SDK3.Components;
using VRC.SDK3.Components.Video;
using VRC.SDK3.Video.Components.Base;

[UdonBehaviourSyncMode(BehaviourSyncMode.None)]
public class VideoLabController : UdonSharpBehaviour
{
    public BaseVRCVideoPlayer[] players;
    public GameObject[] screens, pages;
    public string[] ids, names, kinds, domains, english, russian;
    public VRCUrl[] urls;
    public int[] smoke, groups;
    public bool[] experimental;
    public int codecCount;
    public VRCUrlInputField input;
    public Text[] captions, rows, engines;
    public Text selection, hosting, groupLabel, runLabel, summary, diagnostics, status, progress, picture, sound;
    public Button[] idleButtons, tabs;
    public Button stop, markPicture, markSound, hostPlay, runGroup, revisit;

    private const int Idle = 0, Waiting = 1, Loading = 2, Playing = 3, Reviewing = 4;
    private int state, page, group, codec, host, firstRow, slot, step, count;
    private int[] queue, starts, positions, pictures, sounds;
    private string[] results;
    private VRCUrl direct;
    private float earliest, requested, started, nextTick, lastMotion, origin, peak, reviewUntil;
    private bool ru, ready;

    private void Start()
    {
        Debug.Log("[VideoLab:v1] BEGIN");
        int slots = (ids.Length + 1) * 2;
        queue = new int[slots];
        starts = new int[slots];
        positions = new int[slots];
        results = new string[slots];
        pictures = new int[slots];
        sounds = new int[slots];
        for (int i = 0; i < slots; i++) ResetSlot(i);
        host = codecCount;
        group = groups[host];
        Show(0);
    }

    private void ResetSlot(int i)
    {
        starts[i] = -1;
        positions[i] = 0;
        results[i] = "";
        pictures[i] = 0;
        sounds[i] = 0;
    }

    private string T(string en, string russianText) => ru ? russianText : en;
    private string Engine(int i) => i % 2 == 0 ? "AVPro" : "Unity";
    private bool Manual(int i) => i / 2 == ids.Length;
    private string Kind(int i) => Manual(i) ? "manual" : kinds[i / 2];
    private bool Applicable(int i) => Kind(i) != "live" || i % 2 == 0;
    private bool Configured(int i) => !VRCUrl.IsNullOrEmpty(urls[i / 2]);
    private string NameOfCase(int i) => Manual(i) ? T("Manual URL", "Свой URL") : names[i / 2];
    private string Code(int value) => value == 0 ? "?" : value == 1 ? "Y" : "N";
    private string Mark(int value) => value == 0 ? "?" : value == 1 ? T("Yes", "Да") : T("No", "Нет");
    private string Picture(int i) => Kind(i) == "audio" ? "—" : Mark(pictures[i]);
    private string GroupName() => group == 0 ? T("Trusted", "Доверенные") : group == 1 ? T("Regional", "Региональные") : T("Community", "Сообщество");

    private string Outcome(int i)
    {
        if (!Applicable(i)) return T("N/A", "Неприменимо");
        if (!Manual(i) && !Configured(i)) return T("Not configured", "Не настроено");
        string code = results[i];
        if (code == "") return T("Not tested", "Нет попыток");
        if (code == "Complete") return T("Complete", "До конца");
        if (code == "Sampled") return T("Sampled", "Проба пройдена");
        if (code == "LiveStarted") return T("Live started", "Эфир запущен");
        if (code == "EarlyEnd") return T("Early end", "Ранний конец");
        if (code == "StartTimeout") return T("Start timeout", "Таймаут старта");
        if (code == "EndTimeout") return T("End timeout", "Таймаут конца");
        if (code == "Stalled") return T("Stalled", "Нет движения");
        if (code == "Stopped") return T("Stopped", "Остановлено");
        return code;
    }

    private string Phase()
    {
        if (state == Waiting) return T("Queued · URL cooldown", "В очереди · пауза URL");
        if (state == Loading) return ready ? T("Ready · awaiting start", "Готово · ждём старта") : T("Loading", "Загрузка");
        if (state == Playing) return T("Playing", "Воспроизведение");
        return state == Reviewing ? T("Review", "Оценка") : T("Idle", "Ожидание");
    }

    private string Comparison(int i)
    {
        if (!Applicable(i)) return "—";
        if (!Configured(i)) return T("Not set", "Нет URL");
        return Outcome(i) + "   " + Picture(i) + " / " + Mark(sounds[i]);
    }

    private void ResultsPage()
    {
        int startedCount = 0, complete = 0, sampled = 0, live = 0, errors = 0;
        for (int i = 0; i < ids.Length * 2; i++)
        {
            string code = results[i];
            if (code == "") continue;
            if (starts[i] >= 0) startedCount++;
            if (code == "Complete") complete++;
            else if (code == "Sampled") sampled++;
            else if (code == "LiveStarted") live++;
            else if (code != "Stopped") errors++;
        }
        summary.text = T("Starts ", "Стартов ") + startedCount + T("   Full ", "   Полных ") + complete +
            T("   Samples ", "   Проб ") + sampled + T("   Live ", "   Эфир ") + live + T("   Errors ", "   Ошибок ") + errors;
        for (int r = 0; r < rows.Length; r++)
        {
            int k = firstRow + r;
            rows[r].text = k >= ids.Length ? "" : (slot / 2 == k ? "> " : "") + (k + 1) + ". " + names[k] +
                "\nAVPro: " + Comparison(2 * k) + "      Unity: " + Comparison(2 * k + 1);
        }
        revisit.interactable = state == Idle && !Manual(slot) && Configured(slot);
    }

    private void Timing()
    {
        if (page != 3) return;
        string domain = Manual(slot) ? T("hidden", "скрыт") : domains[slot / 2];
        diagnostics.text = Engine(slot) + "   /   " + Kind(slot) + "   /   " + domain + "\n" +
            T("Queue: ", "Очередь: ") + (count > 0 ? (step + 1) + " / " + count : "—") + "   ·   " + Phase() + "\n" +
            T("Start: ", "Старт: ") + (starts[slot] < 0 ? "—" : starts[slot] + " ms") +
            T("    Position: ", "    Позиция: ") + (Kind(slot) == "live" ? "—" : positions[slot] + " ms") +
            "\n" + T("Outcome: ", "Итог: ") + (results[slot] == "" ? "—" : results[slot]);
    }

    private void Refresh()
    {
        bool idle = state == Idle;
        for (int i = 0; i < idleButtons.Length; i++) idleButtons[i].interactable = idle;
        for (int i = 0; i < engines.Length; i++) engines[i].text = Engine(slot);
        input.interactable = idle;
        stop.interactable = !idle;
        bool canMark = state == Playing || (state != Waiting && results[slot] != "");
        markPicture.interactable = canMark && Kind(slot) != "audio";
        markSound.interactable = canMark;
        picture.text = T("Picture: ", "Видео: ") + Picture(slot);
        sound.text = T("Sound: ", "Звук: ") + Mark(sounds[slot]);
        progress.text = (count > 0 ? (step + 1) + " / " + count + "   ·   " : "") + Engine(slot) + "   ·   " + NameOfCase(slot);
        status.text = state == Waiting || state == Loading || state == Playing ? Phase() : Outcome(slot);
        if (page == 0) selection.text = ids[codec];
        if (page == 1)
        {
            int pair = host * 2 + slot % 2;
            groupLabel.text = GroupName();
            string tag = experimental[host] ? T("   ·   Experimental", "   ·   Эксперимент") : "";
            hosting.text = names[host] + "   ·   " + kinds[host] + tag + "\n" + domains[host] + "\n" +
                (group == 0 ? T("VRChat allowlist", "В списке VRChat") : T("Untrusted URL", "Вне списка VRChat")) + "   ·   " +
                (!Configured(pair) ? T("Not configured · set in Unity", "Нет URL · настройте в Unity") : Outcome(pair));
            if (!Applicable(pair)) hosting.text += T("\nUnity: N/A for live", "\nUnity: эфир неприменим");
            hostPlay.interactable = idle && Configured(pair) && Applicable(pair);
            int requests = GroupPairs(false);
            runLabel.text = T("Run configured · ", "Запуск настроенных · ") + requests;
            runGroup.interactable = idle && requests > 0;
        }
        if (page == 2) ResultsPage();
        Timing();
    }

    public void _Language()
    {
        ru = !ru;
        for (int i = 0; i < captions.Length; i++) captions[i].text = ru ? russian[i] : english[i];
        Refresh();
    }

    private void Select(int k)
    {
        if (k < codecCount) codec = k;
        else { host = k; group = groups[k]; }
        if (slot / 2 != k) count = 0;
        slot = 2 * k + slot % 2;
    }

    private void Show(int tab)
    {
        page = tab;
        for (int i = 0; i < pages.Length; i++)
        {
            pages[i].SetActive(i == tab);
            tabs[i].interactable = i != tab;
        }
        if (state == Idle && tab < 2) Select(tab == 0 ? codec : host);
        if (tab == 2) firstRow = Manual(slot) ? 0 : slot / 2 / rows.Length * rows.Length;
        Refresh();
    }

    public void _Codecs() => Show(0);
    public void _Hosting() => Show(1);
    public void _Results() => Show(2);
    public void _Diagnostics() => Show(3);
    public void _Prev() => Browse(-1);
    public void _Next() => Browse(1);
    private void Browse(int direction)
    {
        if (state != Idle) return;
        if (page == 0) Select((codec + direction + codecCount) % codecCount);
        else if (page == 1)
        {
            int n = ids.Length - codecCount;
            int k = host;
            do { k = codecCount + (k - codecCount + direction + n) % n; } while (groups[k] != group);
            Select(k);
        }
        else if (page == 2)
        {
            int total = (ids.Length + rows.Length - 1) / rows.Length;
            firstRow = (firstRow / rows.Length + direction + total) % total * rows.Length;
        }
        Refresh();
    }

    public void _Group()
    {
        if (state != Idle) return;
        group = (group + 1) % 3;
        for (int k = codecCount; k < ids.Length; k++) if (groups[k] == group) { Select(k); break; }
        Refresh();
    }

    private void Row(int offset)
    {
        if (state != Idle || firstRow + offset >= ids.Length) return;
        Select(firstRow + offset);
        Refresh();
    }
    public void _Row0() => Row(0);
    public void _Row1() => Row(1);
    public void _Row2() => Row(2);
    public void _Row3() => Row(3);
    public void _Revisit() { if (revisit.interactable) Show(slot / 2 < codecCount ? 0 : 1); }
    public void _Engine()
    {
        if (state != Idle) return;
        slot = slot % 2 == 0 ? slot + 1 : slot - 1;
        count = 0;
        Refresh();
    }

    public void _Picture() { if (markPicture.interactable) Record(true); }
    public void _Sound() { if (markSound.interactable) Record(false); }
    private void Record(bool video)
    {
        if (video) pictures[slot] = (pictures[slot] + 1) % 3;
        else sounds[slot] = (sounds[slot] + 1) % 3;
        if (state != Playing) LogSlot(slot);
        Refresh();
    }

    private void LogSlot(int i)
    {
        if (Manual(i) || results[i] == "") return;
        Debug.Log("[VideoLab:v1] RESULT " + ids[i / 2] + " " + Engine(i) + " " + results[i] + " " + starts[i] + " " +
            positions[i] + " " + (Kind(i) == "audio" ? "-" : Code(pictures[i])) + " " + Code(sounds[i]));
    }
    public void _Export()
    {
        if (state != Idle) return;
        for (int i = 0; i < ids.Length * 2; i++) LogSlot(i);
        progress.text = T("Finished results written to output log", "Итоги записаны в output log");
    }

    public void _Play()
    {
        if (state != Idle) return;
        int pair = (page == 1 ? host : codec) * 2 + slot % 2;
        if (!Configured(pair) || !Applicable(pair)) return;
        queue[0] = pair;
        Begin(1);
    }
    public void _Direct()
    {
        if (state != Idle) return;
        VRCUrl url = input.GetUrl();
        if (VRCUrl.IsNullOrEmpty(url)) { progress.text = T("Enter a URL first", "Введите URL"); return; }
        if (VRCUrl.IsNullOrEmpty(direct) || direct.Get() != url.Get())
        {
            ResetSlot(ids.Length * 2);
            ResetSlot(ids.Length * 2 + 1);
        }
        direct = url;
        queue[0] = ids.Length * 2 + slot % 2;
        Begin(1);
    }
    public void _Smoke() => Codecs(true);
    public void _Matrix() => Codecs(false);
    private void Codecs(bool quick)
    {
        if (state != Idle) return;
        int n = quick ? smoke.Length : codecCount;
        for (int i = 0; i < n; i++)
        {
            int pair = 2 * (quick ? smoke[i] : i);
            queue[2 * i] = pair;
            queue[2 * i + 1] = pair + 1;
        }
        Begin(2 * n);
    }
    private int GroupPairs(bool enqueue)
    {
        int n = 0;
        for (int i = codecCount * 2; i < ids.Length * 2; i++)
        {
            if (groups[i / 2] != group || !Configured(i) || !Applicable(i)) continue;
            if (enqueue) queue[n] = i;
            n++;
        }
        return n;
    }
    public void _RunGroup() { if (state == Idle) Begin(GroupPairs(true)); }
    private void Begin(int n)
    {
        if (n == 0) return;
        count = n;
        step = 0;
        QueueCase();
    }
    private void QueueCase()
    {
        slot = queue[step];
        if (!Manual(slot)) Select(slot / 2);
        state = Waiting;
        Refresh();
    }

    private void Update()
    {
        if (state == Idle) return;
        float now = Time.realtimeSinceStartup;
        if (now < nextTick) return;
        nextTick = now + 0.25f;
        if (state == Waiting)
        {
            if (now < earliest) return;
            earliest = now + 5.5f;
            requested = now;
            ready = false;
            ResetSlot(slot);
            state = Loading;
            Refresh();
            players[slot % 2].PlayURL(Manual(slot) ? direct : urls[slot / 2]);
        }
        else if (state == Loading && now - requested >= 20f) Finish("StartTimeout");
        else if (state == Playing)
        {
            if (Kind(slot) == "live")
            {
                if (now - started >= 10f) Finish("LiveStarted");
                return;
            }
            Observe(now);
            if (Sampled()) Finish("Sampled");
            else if (now - lastMotion >= 6f) Finish("Stalled");
            else if (!Manual(slot) && now - started >= 30f) Finish("EndTimeout");
            else
            {
                status.text = Phase() + "   " + (positions[slot] / 1000f).ToString("0.0") + " s";
                Timing();
            }
        }
        else if (state == Reviewing && now >= reviewUntil) { step++; QueueCase(); }
    }

    private void Observe(float now)
    {
        float t = players[slot % 2].GetTime();
        if (t >= 0f && t < 2147483f)
        {
            positions[slot] = (int)(t * 1000f);
            if (t > peak + 0.05f) { lastMotion = now; peak = t; }
        }
    }
    private bool Sampled() => !Manual(slot) && slot / 2 >= codecCount && positions[slot] >= (origin + 10f) * 1000f;
    public void _Ready(int source)
    {
        if (source != slot % 2 || state != Loading) return;
        ready = true;
        Refresh();
    }
    public void _Started(int source)
    {
        if (source != slot % 2 || state != Loading) return;
        started = Time.realtimeSinceStartup;
        if (started - requested > 20f) { Finish("StartTimeout"); return; }
        starts[slot] = (int)((started - requested) * 1000f);
        state = Playing;
        lastMotion = started;
        peak = 0f;
        if (Kind(slot) != "live") Observe(started);
        origin = positions[slot] / 1000f;
        screens[source].SetActive(Kind(slot) != "audio");
        Refresh();
    }
    public void _Ended(int source)
    {
        if (source != slot % 2 || state != Playing) return;
        if (Kind(slot) == "live") { Finish(Time.realtimeSinceStartup - started >= 10f ? "LiveStarted" : "EarlyEnd"); return; }
        // Some players reset to zero before the end event. Keep the last observed position in that case.
        int last = positions[slot];
        Observe(Time.realtimeSinceStartup);
        if (positions[slot] == 0) positions[slot] = last;
        bool complete = Manual(slot) ? positions[slot] > 0 : slot / 2 < codecCount && positions[slot] >= 14000;
        Finish(complete ? "Complete" : Sampled() ? "Sampled" : "EarlyEnd");
    }
    public void _Error(int source, VideoError error)
    {
        if (source != slot % 2 || (state != Loading && state != Playing)) return;
        Finish(error.ToString());
    }
    public void _Stop()
    {
        if (state == Idle) return;
        count = step + 1;
        if (state == Loading || state == Playing) Finish("Stopped");
        else { state = Idle; count = 0; Refresh(); }
    }
    private void Finish(string reason)
    {
        state = step + 1 < count ? Reviewing : Idle;
        reviewUntil = Time.realtimeSinceStartup + 2f;
        results[slot] = reason;
        players[slot % 2].Stop();
        screens[slot % 2].SetActive(false);
        LogSlot(slot);
        Refresh();
    }
}
