#pragma once
// Firmware entry point.  All wiring lives in App::run(); main() only calls it.

#include <memory>

namespace vtg {

class App {
public:
    App();
    ~App();
    void run();

private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
};

}  // namespace vtg
