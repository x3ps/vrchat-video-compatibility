using UdonSharp;
using VRC.SDK3.Components.Video;

// Video callbacks go to the Udon behaviours on the player's own GameObject.
[UdonBehaviourSyncMode(BehaviourSyncMode.None)]
public class VideoLabEvents : UdonSharpBehaviour
{
    public VideoLabController lab;
    public int backend;

    public override void OnVideoReady() => lab._Ready(backend);
    public override void OnVideoStart() => lab._Started(backend);
    public override void OnVideoEnd() => lab._Ended(backend);
    public override void OnVideoError(VideoError error) => lab._Error(backend, error);
}
