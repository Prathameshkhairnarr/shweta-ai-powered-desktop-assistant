"""Validate the identity of the opened file, not only its pre-open pathname."""
import os
from pathlib import Path


def opened_path(stream):
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        import msvcrt
        get_name = ctypes.WinDLL("kernel32", use_last_error=True).GetFinalPathNameByHandleW
        get_name.argtypes = [wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD]
        get_name.restype = wintypes.DWORD
        buffer = ctypes.create_unicode_buffer(32768)
        size = get_name(msvcrt.get_osfhandle(stream.fileno()), buffer, len(buffer), 0)
        if not size or size >= len(buffer):
            raise OSError("Cannot validate opened file")
        name = buffer.value
        if name.startswith('\\\\?\\UNC\\'):
            name = '\\\\' + name[8:]
        elif name.startswith('\\\\?\\'):
            name = name[4:]
        return Path(name)
    descriptor = Path('/proc/self/fd') / str(stream.fileno())
    if not descriptor.exists():
        raise OSError("Handle validation unsupported on this system")
    return Path(os.readlink(descriptor))


def open_checked(path, validator, max_size):
    stream = open(path, 'rb')
    try:
        actual = opened_path(stream)
        allowed, _ = validator(str(actual))
        if not allowed or os.fstat(stream.fileno()).st_size > max_size:
            raise PermissionError("File is outside the allowed sharing policy")
        return stream
    except BaseException:
        stream.close()
        raise


REMOTE_FILE_WRITES = {"create_file", "create_folder", "rename_file", "move_file",
                      "copy_file", "delete_file", "compress_folder", "extract_zip"}


def remote_paths_allowed(action, params, roots):
    try:
        return _remote_paths_allowed(action, params, roots)
    except (OSError, ValueError, TypeError, AttributeError):
        return False


def _remote_paths_allowed(action, params, roots):
    """Remote file tools stay in explicit user folders; local policy is unchanged."""
    relevant = REMOTE_FILE_WRITES | {"open_file", "list_files", "search_file", "search_and_open"}
    if action not in relevant:
        return True
    from assistant.skills import files
    paths = []
    if action in ("create_file", "create_folder"):
        name = params.get("filename" if action == "create_file" else "foldername", "")
        paths.append(files.DESKTOP / name)
    elif action == "rename_file":
        source = files._resolve_path(params.get("old_name", params.get("filename", "")))
        paths.extend((source, source.parent / params.get("new_name", "")))
    elif action in ("move_file", "copy_file"):
        paths.append(files._resolve_path(params.get("filename", "")))
        destination = params.get("destination", "")
        mapping = {"desktop": files.DESKTOP, "documents": files.DOCUMENTS, "downloads": files.DOWNLOADS}
        paths.append(mapping.get(destination.lower(), files.HOME / destination))
    elif action == "compress_folder":
        source = files._resolve_path(params.get("folder_path", ""))
        paths.extend((source, source.parent / (source.name + '.zip')))
    elif action == "extract_zip":
        source = files._resolve_path(params.get("zip_path", ""))
        paths.extend((source, files.DESKTOP / params["extract_to"] if params.get("extract_to") else source.with_suffix('')))
    elif action in ("search_file", "search_and_open"):
        # An unrestricted recursive search can disclose paths outside remote scope.
        if not params.get("location"):
            return False
        paths.append(Path(params["location"]))
    elif action == "list_files":
        paths.append(files._resolve_path(params.get("folder", "")))
    else:
        paths.append(files._resolve_path(params.get("filename", "")))
    try:
        allowed_roots = [Path(root).resolve() for root in roots]
        return all(any(path.resolve().is_relative_to(root) for root in allowed_roots) for path in paths)
    except (OSError, ValueError, TypeError):
        return False
