"""Join the rendered scene videos and subtitles of one topic into one video (ffmpeg).

Taken from TheoremExplainAgent (src/core/video_renderer.py, VideoRenderer.combine_videos),
turned into a plain function: output_dir replaces self.output_dir. Behaviour unchanged.
"""
import os
import re
import subprocess
import shutil
import sys
import traceback


def combine_videos(output_dir: str, topic: str, partial: bool = False):
    """Combine all videos and subtitle files for a specific topic using ffmpeg.

    Args:
        topic (str): Topic name to combine videos for
        partial (bool): If True, combine the scenes that rendered, skip missing ones and
            write <topic>_combined_partial.mp4. Default False: abort if any scene is
            missing (a full video is an evaluation metric).

    This function will:
    - Find all scene videos and subtitles
    - Combine videos with or without audio
    - Merge subtitle files with correct timing
    - Save combined video and subtitles to output directory
    """
    file_prefix = topic.lower()
    file_prefix = re.sub(r'[^a-z0-9_]+', '_', file_prefix)
    search_path = os.path.join(output_dir, file_prefix, "media", "videos")

    # Create output directory if it doesn't exist
    video_output_dir = os.path.join(output_dir, file_prefix)
    os.makedirs(video_output_dir, exist_ok=True)

    suffix = "_combined_partial" if partial else "_combined"
    output_video_path = os.path.join(video_output_dir, f"{file_prefix}{suffix}.mp4")
    output_srt_path = os.path.join(video_output_dir, f"{file_prefix}{suffix}.srt")

    if os.path.exists(output_video_path) and os.path.exists(output_srt_path):
        print(f"Combined video and subtitles already exist at {output_video_path}, not combining again.")
        return

    # Get scene count from outline
    scene_outline_path = os.path.join(output_dir, file_prefix, f"{file_prefix}_scene_outline.txt")
    if not os.path.exists(scene_outline_path):
        print(f"Warning: Scene outline file not found at {scene_outline_path}. Cannot determine scene count.")
        return
    with open(scene_outline_path) as f:
        plan = f.read()
    scene_outline = re.search(r'(<SCENE_OUTLINE>.*?</SCENE_OUTLINE>)', plan, re.DOTALL).group(1)
    scene_count = len(re.findall(r'<SCENE_(\d+)>[^<]', scene_outline))

    # Find all scene folders and videos
    scene_folders = []
    for root, dirs, files in os.walk(search_path):
        for dir in dirs:
            if dir.startswith(file_prefix + "_scene"):
                scene_folders.append(os.path.join(root, dir))

    scene_videos = []
    scene_subtitles = []
    missing = []

    for scene_num in range(1, scene_count + 1):
        folders = [f for f in scene_folders if int(f.split("scene")[-1].split("_")[0]) == scene_num]
        if not folders:
            print(f"Warning: Missing scene {scene_num}")
            missing.append(scene_num)
            continue

        folders.sort(key=lambda f: int(f.split("_v")[-1]))

        # Find the latest version that actually contains a video file
        folder = None
        for f in reversed(folders):
            video_dir = os.path.join(f, "1080p60")
            if os.path.exists(video_dir) and any(filename.endswith('.mp4') for filename in os.listdir(video_dir)):
                folder = f
                break

        if not folder:
            print(f"Warning: Missing scene {scene_num}")
            missing.append(scene_num)
            continue

        video_found = False
        subtitles_found = False
        for filename in os.listdir(os.path.join(folder, "1080p60")):
            if filename.endswith('.mp4'):
                scene_videos.append(os.path.join(folder, "1080p60", filename))
                video_found = True
            elif filename.endswith('.srt'):
                scene_subtitles.append(os.path.join(folder, "1080p60", filename))
                subtitles_found = True

        if not video_found:
            print(f"Warning: Missing video for scene {scene_num}")
        if not subtitles_found:
            scene_subtitles.append(None)

    if partial:
        if not scene_videos:
            print("Partial combine: no rendered scenes found, nothing to combine.")
            return
        print(f"Partial combine: combining {len(scene_videos)} of {scene_count} scenes; "
              f"missing scenes: {missing if missing else 'none'}")
    elif len(scene_videos) != scene_count:
        print("Not all videos/subtitles are found, aborting video combination.")
        return

    try:
        import ffmpeg # You might need to install ffmpeg-python package: pip install ffmpeg-python
        from tqdm import tqdm

        print("Analyzing video streams...")
        # Check if videos have audio streams
        has_audio = []
        for video in tqdm(scene_videos, desc="Checking audio streams"):
            probe = ffmpeg.probe(video)
            audio_streams = [stream for stream in probe['streams'] if stream['codec_type'] == 'audio']
            has_audio.append(len(audio_streams) > 0)

        print("Preparing video combination...")
        # If any video has audio, we need to ensure all videos have audio streams
        if any(has_audio):
            # Create list to store video and audio streams
            streams = []
            for video, has_aud in tqdm(list(zip(scene_videos, has_audio)), desc="Processing videos"):
                if has_aud:
                    # Video has audio, use as is
                    input_vid = ffmpeg.input(video)
                    streams.extend([input_vid['v'], input_vid['a']])
                else:
                    # Video lacks audio, add silent audio
                    input_vid = ffmpeg.input(video)
                    # Generate silent audio for the duration of the video
                    probe = ffmpeg.probe(video)
                    duration = float(probe['streams'][0]['duration'])
                    silent_audio = ffmpeg.input(f'anullsrc=channel_layout=stereo:sample_rate=44100',
                                              f='lavfi', t=duration)['a']
                    streams.extend([input_vid['v'], silent_audio])

            print("Combining videos with audio...")
            try:
                # Concatenate all streams using optimized CPU encoding settings
                concat = ffmpeg.concat(*streams, v=1, a=1, unsafe=True)
                process = (
                    concat
                    .output(output_video_path,
                           **{'c:v': 'libx264',
                              'c:a': 'aac',
                              'preset': 'veryfast',    # Changed from ultrafast for better speed/quality balance
                              'crf': '28',             # Same quality setting
                              'threads': '0',          # Use all CPU threads
                              'tune': 'fastdecode',    # Optimize for decoding speed
                              'profile:v': 'baseline', # Simpler profile for faster encoding
                              'level': '4.0',
                              'x264-params': 'aq-mode=0:no-deblock:no-cabac:ref=1:subme=0:trellis=0:weightp=0',  # Added aggressive speed optimizations
                              'movflags': '+faststart',
                              'stats': None,
                              'progress': 'pipe:1'})
                    .overwrite_output()
                    .run_async(pipe_stdout=True, pipe_stderr=True)
                )
                # changes
                 # Drain stderr in a background thread so its pipe buffer
                # never fills up and blocks ffmpeg (classic subprocess deadlock).
                import threading
                stderr_lines = []
                def _drain_stderr(proc, collected):
                    for line in iter(proc.stderr.readline, b''):
                        collected.append(line)
                stderr_thread = threading.Thread(target=_drain_stderr, args=(process, stderr_lines), daemon=True)
                stderr_thread.start()
                # Process progress output
                while True:
                    line = process.stdout.readline().decode('utf-8')
                    if not line:
                        break
                    if 'frame=' in line:
                        sys.stdout.write('\rProcessing: ' + line.strip())
                        sys.stdout.flush()

                # Wait for the process to complete and capture output
                stdout, stderr = process.communicate()
                print("\nEncoding complete!")

            except ffmpeg.Error as e:
                print(f"FFmpeg stdout:\n{e.stdout.decode('utf8')}")
                print(f"FFmpeg stderr:\n{e.stderr.decode('utf8')}")
                raise
        else:
            # No videos have audio, concatenate video streams only
            streams = []
            for video in tqdm(scene_videos, desc="Processing videos"):
                streams.append(ffmpeg.input(video)['v'])

            print("Combining videos without audio...")
            try:
                concat = ffmpeg.concat(*streams, v=1, unsafe=True)
                process = (
                    concat
                    .output(output_video_path,
                           **{'c:v': 'libx264',
                              'preset': 'medium',
                              'crf': '23',
                              'stats': None,  # Enable progress stats
                              'progress': 'pipe:1'})  # Output progress to pipe
                    .overwrite_output()
                    .run_async(pipe_stdout=True, pipe_stderr=True)
                )

                # Process progress output
                while True:
                    line = process.stdout.readline().decode('utf-8')
                    if not line:
                        break
                    if 'frame=' in line:
                        sys.stdout.write('\rProcessing: ' + line.strip())
                        sys.stdout.flush()

                # Wait for the process to complete and capture output
                stdout, stderr = process.communicate()
                print("\nEncoding complete!")

            except ffmpeg.Error as e:
                print(f"FFmpeg stdout:\n{e.stdout.decode('utf8')}")
                print(f"FFmpeg stderr:\n{e.stderr.decode('utf8')}")
                raise

        print(f"Successfully combined videos into {output_video_path}")

        # Handle subtitle combination (existing subtitle code remains the same)
        if scene_subtitles:
            with open(output_srt_path, 'w', encoding='utf-8') as outfile:
                current_time_offset = 0
                subtitle_index = 1

                for srt_file, video_file in zip(scene_subtitles, scene_videos):
                    if srt_file is None:
                        continue

                    with open(srt_file, 'r', encoding='utf-8') as infile:
                        lines = infile.readlines()
                        i = 0
                        while i < len(lines):
                            line = lines[i].strip()
                            if line.isdigit():  # Subtitle index
                                outfile.write(f"{subtitle_index}\n")
                                subtitle_index += 1
                                i += 1

                                # Time codes line
                                time_line = lines[i].strip()
                                start_time, end_time = time_line.split(' --> ')

                                # Convert time codes and add offset
                                def adjust_time(time_str, offset):
                                    h, m, s = time_str.replace(',', '.').split(':')
                                    total_seconds = float(h) * 3600 + float(m) * 60 + float(s) + offset
                                    h = int(total_seconds // 3600)
                                    m = int((total_seconds % 3600) // 60)
                                    s = total_seconds % 60
                                    return f"{h:02d}:{m:02d}:{s:06.3f}".replace('.', ',')

                                new_start = adjust_time(start_time, current_time_offset)
                                new_end = adjust_time(end_time, current_time_offset)
                                outfile.write(f"{new_start} --> {new_end}\n")
                                i += 1

                                # Subtitle text (could be multiple lines)
                                while i < len(lines) and lines[i].strip():
                                    outfile.write(lines[i])
                                    i += 1
                                outfile.write('\n')
                            else:
                                i += 1

                    # Update time offset using ffprobe
                    probe = ffmpeg.probe(video_file)
                    duration = float(probe['streams'][0]['duration'])
                    current_time_offset += duration

        print(f"Successfully combined videos into {output_video_path}")
        if scene_subtitles:
            print(f"Successfully combined subtitles into {output_srt_path}")

    except Exception as e:
        print(f"Error combining videos and subtitles: {e}")
        traceback.print_exc()
