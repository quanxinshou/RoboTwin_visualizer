from __future__ import annotations

import argparse
import io
import json
from pathlib import Path

import h5py
from PIL import Image


VISUALIZER_ROOT = Path(__file__).resolve().parent
WORKSPACE_ROOT = VISUALIZER_ROOT.parent
DATASET_NAME = "aloha-agilex_clean_50"
DEFAULT_DATA_ROOT = WORKSPACE_ROOT / "RoboTwin2.0"
OUTPUT_PATH = VISUALIZER_ROOT / "manifest.json"
TASK_MANIFEST_DIR = VISUALIZER_ROOT / "task_manifests"
EXPORT_CACHE_DIR = VISUALIZER_ROOT / ".cache" / "frame_exports"
EXPORT_VERSION = 3
CAMERAS = [
    "head_camera",
    "front_camera",
    "left_wrist_camera",
    "right_wrist_camera",
]
HDF5_CAMERA_MAP = {
    "head_camera": "head_camera",
    "front_camera": "front_camera",
    "left_wrist_camera": "left_camera",
    "right_wrist_camera": "right_camera",
}


def load_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def episode_sort_key(path: Path) -> int:
    return int(path.stem.replace("episode", ""))


def to_repo_relative(path: Path) -> str:
    return path.resolve().relative_to(WORKSPACE_ROOT.resolve()).as_posix()


def decode_rgb(blob: bytes) -> Image.Image:
    img = Image.open(io.BytesIO(blob)).convert("RGB")
    return img


def load_export_state(path: Path) -> dict | None:
    if not path.exists():
        return None
    try:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return None


def export_state_path(dataset_dir: Path, episode_name: str) -> Path:
    task_name = dataset_dir.parent.name
    dataset_name = dataset_dir.name
    return EXPORT_CACHE_DIR / task_name / dataset_name / f"{episode_name}.json"


def expected_frame_path(frame_root: Path, camera: str, episode_name: str, frame_idx: int) -> Path:
    return frame_root / camera / episode_name / f"frame_{frame_idx:05d}.jpg"


def camera_frames_complete(frame_root: Path, episode_name: str, total_frames: int) -> bool:
    if total_frames <= 0:
        return True
    last_idx = total_frames - 1
    for camera in CAMERAS:
        first_path = expected_frame_path(frame_root, camera, episode_name, 0)
        last_path = expected_frame_path(frame_root, camera, episode_name, last_idx)
        if not first_path.exists() or not last_path.exists():
            return False
    return True


def ensure_camera_frames(dataset_dir: Path, episode_name: str) -> None:
    h5_path = dataset_dir / "data" / f"{episode_name}.hdf5"
    if not h5_path.exists():
        return

    frame_root = dataset_dir / "frame_images"
    state_path = export_state_path(dataset_dir, episode_name)
    h5_stat = h5_path.stat()
    cached_state = load_export_state(state_path)
    export_is_current = cached_state and cached_state.get("export_version") == EXPORT_VERSION
    if export_is_current:
        if (
            cached_state.get("export_version") == EXPORT_VERSION
            and cached_state.get("size") == h5_stat.st_size
            and cached_state.get("mtime_ns") == h5_stat.st_mtime_ns
            and camera_frames_complete(
                frame_root,
                episode_name,
                int(cached_state.get("total_frames", 0)),
            )
        ):
            return

    with h5py.File(h5_path, "r") as f:
        total_frames = len(f["observation/head_camera/rgb"])
        if export_is_current and camera_frames_complete(frame_root, episode_name, total_frames):
            state_path.parent.mkdir(parents=True, exist_ok=True)
            with state_path.open("w", encoding="utf-8") as state_file:
                json.dump(
                    {
                        "export_version": EXPORT_VERSION,
                        "size": h5_stat.st_size,
                        "mtime_ns": h5_stat.st_mtime_ns,
                        "total_frames": total_frames,
                    },
                    state_file,
                    ensure_ascii=True,
                )
                state_file.write("\n")
            return

        for public_camera, hdf5_camera in HDF5_CAMERA_MAP.items():
            rgb_key = f"observation/{hdf5_camera}/rgb"
            if rgb_key not in f:
                continue

            out_dir = frame_root / public_camera / episode_name
            existing_first = expected_frame_path(frame_root, public_camera, episode_name, 0)
            existing_last = expected_frame_path(frame_root, public_camera, episode_name, total_frames - 1)
            if export_is_current and existing_first.exists() and existing_last.exists():
                continue

            out_dir.mkdir(parents=True, exist_ok=True)
            rgb_ds = f[rgb_key]
            for frame_idx in range(len(rgb_ds)):
                img = decode_rgb(rgb_ds[frame_idx])
                img.save(out_dir / f"frame_{frame_idx:05d}.jpg", quality=95)

    state_path.parent.mkdir(parents=True, exist_ok=True)
    with state_path.open("w", encoding="utf-8") as state_file:
        json.dump(
            {
                "export_version": EXPORT_VERSION,
                "size": h5_stat.st_size,
                "mtime_ns": h5_stat.st_mtime_ns,
                "total_frames": total_frames,
            },
            state_file,
            ensure_ascii=True,
        )
        state_file.write("\n")


def detect_frame_root(dataset_dir: Path, episode_name: str) -> tuple[str, dict[str, str | None]]:
    frame_root = dataset_dir / "frame_images"
    camera_templates: dict[str, str | None] = {}

    for camera in CAMERAS:
        camera_episode_dir = frame_root / camera / episode_name
        if camera_episode_dir.exists():
            camera_templates[camera] = to_repo_relative(camera_episode_dir / "frame_{frame:05d}.jpg")
        else:
            camera_templates[camera] = None

    composite_episode_dir = frame_root / episode_name
    if composite_episode_dir.exists():
        composite_template = to_repo_relative(composite_episode_dir / "frame_{frame:05d}.jpg")
    else:
        composite_template = None

    return composite_template, camera_templates


def build_goal_frame_map(frame_annotations: list[dict]) -> dict[int, int]:
    goal_frame_by_subtask: dict[int, int] = {}
    if not frame_annotations:
        return goal_frame_by_subtask

    for idx, row in enumerate(frame_annotations):
        subtask_index = int(row["current_subtask_index"])
        frame_id = int(row["frame_id"])
        is_last_row = idx == len(frame_annotations) - 1
        if is_last_row:
            goal_frame_by_subtask[subtask_index] = frame_id
            continue

        next_subtask_index = int(frame_annotations[idx + 1]["current_subtask_index"])
        if next_subtask_index != subtask_index:
            goal_frame_by_subtask[subtask_index] = frame_id
    return goal_frame_by_subtask


def build_episode_payload(dataset_dir: Path, episode_path: Path) -> dict:
    episode_name = episode_path.stem
    episode_data = load_json(episode_path)
    frame_annotations = episode_data.get("frame_annotations", [])
    ensure_camera_frames(dataset_dir, episode_name)
    composite_template, camera_templates = detect_frame_root(dataset_dir, episode_name)
    goal_frame_by_subtask = build_goal_frame_map(frame_annotations)

    frames = []
    for row in frame_annotations:
        subtask_index = int(row["current_subtask_index"])
        frames.append(
            {
                "frame_id": int(row["frame_id"]),
                "current_subtask": row.get("current_subtask", ""),
                "current_subtask_index": subtask_index,
                "moving_instruction": row.get("moving_instruction", ""),
                "goal_frame_id": goal_frame_by_subtask[subtask_index],
            }
        )

    total_subtasks = frame_annotations[0].get("total_subtasks", []) if frame_annotations else []

    return {
        "scene_description": episode_data.get("scene_description", ""),
        "total_frames": len(frame_annotations),
        "total_subtasks": total_subtasks,
        "frames": frames,
        "frame_sources": {
            "composite_template": composite_template,
            "camera_templates": camera_templates,
        },
    }


def list_episode_paths(
    ann_dir: Path,
    episode_filter: str | None = None,
) -> list[Path]:
    episode_paths = [
        path
        for path in ann_dir.glob("episode*.json")
        if path.name != "task_memory.json"
    ]
    if episode_filter:
        episode_paths = [path for path in episode_paths if path.stem == episode_filter]
    return sorted(episode_paths, key=episode_sort_key)


def build_task_payload(
    dataset_dir: Path,
    episode_paths: list[Path],
) -> dict:
    episodes = {}
    for episode_path in episode_paths:
        episodes[episode_path.stem] = build_episode_payload(dataset_dir, episode_path)
    return {
        "dataset_dir": to_repo_relative(dataset_dir),
        "episodes": episodes,
    }


def build_manifest_index(
    data_root: Path,
    task_filter: str | None = None,
    episode_filter: str | None = None,
) -> dict:
    tasks = {}

    for task_dir in sorted(data_root.iterdir()):
        if task_filter and task_dir.name != task_filter:
            continue

        dataset_dir = task_dir / DATASET_NAME
        ann_dir = dataset_dir / "complete_annotation_data"
        if not ann_dir.exists():
            continue

        episode_paths = list_episode_paths(ann_dir, episode_filter=episode_filter)
        if not episode_paths:
            continue

        task_manifest_path = TASK_MANIFEST_DIR / f"{task_dir.name}.json"
        task_payload = build_task_payload(dataset_dir, episode_paths)
        task_manifest_path.parent.mkdir(parents=True, exist_ok=True)
        with task_manifest_path.open("w", encoding="utf-8") as task_file:
            json.dump(
                task_payload,
                task_file,
                ensure_ascii=True,
                separators=(",", ":"),
            )
            task_file.write("\n")

        tasks[task_dir.name] = {
            "dataset_dir": to_repo_relative(dataset_dir),
            "episodes": list(task_payload["episodes"].keys()),
            "task_manifest_path": f"task_manifests/{task_dir.name}.json",
        }

    return {
        "root": data_root.name,
        "dataset_name": DATASET_NAME,
        "cameras": CAMERAS,
        "tasks": tasks,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--data-root",
        type=Path,
        default=DEFAULT_DATA_ROOT,
        help="Dataset root directory. Default: ../RoboTwin2.0",
    )
    parser.add_argument("--task", help="Only include one task directory, for example adjust_bottle")
    parser.add_argument("--episode", help="Only include one episode, for example episode0")
    parser.add_argument("--pretty", action="store_true", help="Write a human-readable manifest with indentation")
    args = parser.parse_args()

    data_root = args.data_root.resolve()
    manifest = build_manifest_index(
        data_root=data_root,
        task_filter=args.task,
        episode_filter=args.episode,
    )
    with OUTPUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(
            manifest,
            f,
            ensure_ascii=True,
            indent=2 if args.pretty else None,
            separators=None if args.pretty else (",", ":"),
        )
        f.write("\n")
    print(f"Wrote {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
