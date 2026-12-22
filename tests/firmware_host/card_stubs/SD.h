#pragma once
// An SD card in memory: enough of arduino-esp32's SD/FS for the modules that
// keep files, with the ways a real card fails on a switch.
#include <algorithm>
#include <cstring>
#include <map>
#include <memory>
#include <set>
#include <string>
#include <vector>
#include "Arduino.h"
#include "SPI.h"

#define FILE_READ "r"
#define FILE_APPEND "a"

inline std::map<std::string, std::string> card_files;
inline std::set<std::string> card_dirs{"/"};
inline bool card_present = true, card_writable = true, card_renames = true;
inline int card_opens = 0;
/** Reads fail once this many bytes of a file have been read. */
inline size_t card_reads_until = SIZE_MAX;

inline std::string parent_of(const std::string& path) {
  const size_t slash = path.rfind('/');
  return slash == 0 ? "/" : path.substr(0, slash);
}

class File {
 public:
  File() = default;
  File(std::string path, bool dir) : path_(std::move(path)), open_(true), dir_(dir) {
    if (!dir)
      return;
    for (const auto& f : card_files)
      if (parent_of(f.first) == path_)
        names_.push_back(f.first);
    for (const auto& d : card_dirs)
      if (d != "/" && parent_of(d) == path_)
        names_.push_back(d);
    // A FAT directory lists in the order entries were made, not by name.
    std::reverse(names_.begin(), names_.end());
  }
  explicit operator bool() const { return open_; }
  bool isDirectory() const { return dir_; }
  size_t size() const { return card_files.count(path_) ? card_files[path_].size() : 0; }
  size_t write(const uint8_t* p, size_t n) {
    if (!card_writable)
      return 0;
    card_files[path_].append(reinterpret_cast<const char*>(p), n);
    return n;
  }
  size_t write(uint8_t c) { return write(&c, 1); }
  int read(uint8_t* out, size_t n) {
    if (at_ >= card_reads_until)
      return -1;
    const std::string& all = card_files[path_];
    n = std::min(n, all.size() - at_);
    memcpy(out, all.data() + at_, n);
    at_ += n;
    return static_cast<int>(n);
  }
  bool seek(uint32_t to) {
    at_ = to;
    return true;
  }
  String getNextFileName() { return next_ < names_.size() ? String(names_[next_++]) : String(); }
  void close() { open_ = false; }

 private:
  std::string path_;
  std::vector<std::string> names_;
  size_t next_ = 0, at_ = 0;
  bool open_ = false, dir_ = false;
};

struct SdStub {
  bool begin(int, SpiStub&, uint32_t, const char*, int, bool = false) { return card_present; }
  void end() {}
  uint64_t totalBytes() { return 1ULL << 30; }
  uint64_t usedBytes() { return 0; }
  bool exists(const char* p) { return card_files.count(p) || card_dirs.count(p); }
  bool mkdir(const char* p) { return card_writable && (card_dirs.insert(p), true); }
  bool rename(const char* from, const char* to) {
    if (!card_renames || !card_files.count(from) || !card_dirs.count(parent_of(to)))
      return false;
    card_files[to] = card_files[from];
    card_files.erase(from);
    return true;
  }
  File open(const char* path, const char* mode = FILE_READ, bool create = false) {
    ++card_opens;
    if (!card_present)
      return File();
    if (card_dirs.count(path))
      return File(path, true);
    if (*mode == 'r')
      return card_files.count(path) ? File(path, false) : File();
    if (create)
      for (std::string d = parent_of(path); d != "/"; d = parent_of(d))
        card_dirs.insert(d);
    if (!card_dirs.count(parent_of(path)))
      return File();
    card_files[path];  // opening to append makes the file
    return File(path, false);
  }
};
inline SdStub SD;
