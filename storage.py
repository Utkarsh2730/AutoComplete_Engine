import json
import os


def load(path):
    try:
        with open(path, encoding="utf-8-sig") as file:
            data = json.load(file)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, RecursionError):
        print("Could not read the saved picks, so starting with none.")
        return {}
    if not isinstance(data, dict):
        print("The saved picks have the wrong shape, so starting with none.")
        return {}
    return data


def save(path, data):
    temp_path = path + ".tmp"
    try:
        with open(temp_path, "w", encoding="utf-8") as file:
            json.dump(data, file, indent=1)
        os.replace(temp_path, path)
    except OSError as error:
        print("Could not save picks:", error)
        return False
    return True


def delete(path):
    try:
        os.remove(path)
    except FileNotFoundError:
        pass
    except OSError as error:
        print("Could not delete picks:", error)
        return False
    return True


def good_counts(data):
    good = {}
    if isinstance(data, dict):
        for word, count in data.items():
            if type(count) is int and 1 <= count <= 1000000:
                good[word] = count
    return good
