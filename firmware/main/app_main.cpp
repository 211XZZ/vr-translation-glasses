#include <memory>

#include "vtg/app.h"

extern "C" void app_main(void) {
    static std::unique_ptr<vtg::App> app;
    app = std::make_unique<vtg::App>();
    app->run();
}
