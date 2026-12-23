#pragma once

// =====================================================================================================================
// The search thread
// =====================================================================================================================

// A thread for the searches, one after another. It starts with the first and waits for the next, because what a search
// keeps for its thread is large: the network's lanes for every ply of a game, the attack rows and the king cache come to
// 19 MB. A thread for each search would allocate and clear them before every move.
//
// Its stack has SEARCH_THREAD_STACK bytes whatever the platform's default for secondary threads is (1 MiB on Windows,
// 512 KiB on macOS). Android uses a smaller, compiler-audited 8 MiB reservation; other platforms use 32 MiB. Pages
// are committed only as the search touches them. If the stack cannot be had, the jobs run on a default thread instead.

#include <condition_variable>
#include <cstddef>
#include <functional>
#include <mutex>
#include <thread>
#ifndef _WIN32
#include <pthread.h>
#endif

namespace luminex {

#if defined(__ANDROID__)
// Android search workers use an 8 MiB pthread stack. The audit workflow
// measures the recursive search frames for the target compiler and rejects
// the build if the conservative estimate reaches this reservation.
inline constexpr std::size_t SEARCH_THREAD_STACK = std::size_t(8) * 1024 * 1024;
#else
inline constexpr std::size_t SEARCH_THREAD_STACK = std::size_t(32) * 1024 * 1024;
#endif

// One thread gives the jobs and waits for them
class SearchThread {
public:
    SearchThread() = default;
    SearchThread(const SearchThread&) = delete;
    SearchThread& operator=(const SearchThread&) = delete;
    ~SearchThread();   // after the job in progress

    void run(std::function<void()> job);   // starts it and returns, after the end of the job before
    void wait();                           // returns once no job runs

private:
    // In thread.cpp, the one file that includes windows.h for them: its macros (small, near, far, interface, ERROR,
    // ...) would collide with names in the others
    void start();
    void loop();

    std::mutex mutex_;                  // guards the next three
    std::condition_variable changed_;
    std::function<void()> job_;
    bool busy_ = false;                 // from run() until the job has ended
    bool quit_ = false;
    bool started_ = false;
#ifdef _WIN32
    void* handle_ = nullptr;   // a HANDLE
#else
    pthread_t thread_{};
#endif
    std::thread fallback_;
};

} // namespace luminex
