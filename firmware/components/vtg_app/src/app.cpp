#include "vtg/app.h"

#include <algorithm>
#include <cstdio>
#include <cstring>
#include <memory>
#include <string>
#include <vector>

#include "button.h"
#include "esp_log.h"
#include "esp_pm.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "nvs_flash.h"
#include "sdkconfig.h"
#include "vtg/audio_capture.h"
#include "vtg/board.h"
#include "vtg/config.h"
#include "vtg/display.h"
#include "vtg/font_half.h"
#include "vtg/font_unifont.h"
#include "vtg/net.h"
#include "vtg/ota.h"
#include "vtg/power.h"
#include "vtg/provisioning.h"
#include "vtg/rle.h"
#include "vtg/subtitle_renderer.h"
#if defined(CONFIG_VTG_SAVER_TREE)
#include "vtg/xmas_tree_anim.h"
using SaverAnim = vtg::TreeAnim;
#else
#include "vtg/idle_anim.h"
using SaverAnim = vtg::IdleAnim;
#endif
#include "vtg/text_layout.h"
#include "vtg/version.h"

namespace vtg {
namespace {

constexpr const char* kTag = "app";
constexpr size_t kQueueDepth = 8;

uint32_t now_ms() { return static_cast<uint32_t>(esp_timer_get_time() / 1000); }

#pragma pack(push, 1)
struct UplinkHeader {
    char magic[4];
    uint16_t seq;
    uint16_t samples;
    uint32_t ts_ms;
};
#pragma pack(pop)

}  // namespace

struct AppEvent {
    Message msg;
    bool link = false;
};

struct App::Impl {
    ConfigStore store;
    DeviceConfig cfg;
    std::unique_ptr<Display> display;
    UnifontFont font;
    ScaledFont small_font{font, 3, 4, 1};  // subtitles: 3/4 Unifont (6x12 / 12x12)
    DisplayInfo info;
    std::unique_ptr<SubtitleRenderer> renderer;
    SaverAnim idle_anim;
    std::unique_ptr<NetService> net;
    std::unique_ptr<AudioCapture> audio;
    PowerMonitor power;
    SubtitleModel subs;
    Framebuffer fb;
    QueueHandle_t queue = nullptr;
    Button button;

    bool text_mode = false;
    bool provisioning = false;
    bool status_showing = false;
    bool status_dirty = false;
    bool dimmed = false;
    uint32_t idle_render_ms = 0;
    bool idle_was_active = false;
    // Fallback setup AP: opened when the station cannot connect (or on
    // request), closed again as soon as the station is back.
    enum class ApState { Off, WifiDown, Manual };
    ApState ap_state = ApState::Off;
    bool boot_confirmed = false;
    uint32_t wifi_seen_ms = 0;
    uint32_t boot_ms = 0;
    uint32_t last_rev = 0;
    uint32_t splash_until = 0;
    uint32_t status_until = 0;
    uint32_t remote_frame_ms = 0;
    uint32_t last_power_ms = 0;
    uint32_t last_audio_log = 0;
    uint32_t last_activity_ms = 0;
    uint32_t last_queue_warn = 0;
    uint16_t audio_seq = 0;

    void run();
    void post(const Message& msg, bool link = false);
    void handle(AppEvent* ev);
    void handle_message(const Message& msg);
    void apply_config(const Message& msg);
    void render_subtitles(uint32_t now);
    void render_status(uint32_t now);
    void show_frame(const Message& msg);
    void toggle_status(uint32_t now);
    void clear(uint32_t now);
    void set_dim(bool on);
    void update_idle(uint32_t now);
    void open_ap(ApState why);
    void close_ap();
    void send_audio();
    std::vector<std::string> subtitle_lines() const;
    std::vector<std::string> status_lines() const;
    std::vector<std::string> setup_lines() const;
};

void App::Impl::post(const Message& msg, bool link) {
    if (!queue) return;
    auto* ev = new (std::nothrow) AppEvent;
    if (!ev) return;
    ev->msg = msg;
    ev->link = link;
    if (xQueueSend(queue, &ev, 0) != pdPASS) {
        delete ev;
        const uint32_t now = now_ms();
        if (now - last_queue_warn > 5000) {
            last_queue_warn = now;
            ESP_LOGW(kTag, "event queue full, dropping");
        }
    }
}

void App::Impl::run() {
    esp_err_t err = nvs_flash_init();
    if (err == ESP_ERR_NVS_NO_FREE_PAGES || err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        nvs_flash_erase();
        err = nvs_flash_init();
    }
    if (err != ESP_OK) ESP_LOGE(kTag, "nvs init: %s", esp_err_to_name(err));

#if CONFIG_PM_ENABLE
    // Frequency scaling only; light sleep would stall I2S capture and the I2C panel.
    esp_pm_config_t pm = {};
    pm.max_freq_mhz = 240;
    pm.min_freq_mhz = 80;
    pm.light_sleep_enable = false;
    if (esp_pm_configure(&pm) != ESP_OK) ESP_LOGW(kTag, "esp_pm_configure failed");
#endif

    store.init();
    cfg = store.load();
    last_activity_ms = now_ms();
    boot_ms = now_ms();
    // The image is confirmed later (see the main loop): with
    // CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE a freshly OTA'd image stays in
    // PENDING_VERIFY until it has run for a while, so one that panics during
    // init is rolled back by the bootloader instead of boot-looping.
    ESP_LOGI(kTag, "running partition: %s", ota_running_partition());

    display = create_display();
    const esp_err_t derr = display ? display->init() : ESP_ERR_INVALID_STATE;
    if (display && derr == ESP_OK) {
        info = display->info();
        text_mode = !info.bitmap;
        if (info.width > 0 && info.height > 0) fb.resize(info.width, info.height);
        renderer = std::make_unique<SubtitleRenderer>(font, info, cfg.max_lines, cfg.show_source);
        if (info.bitmap) renderer->set_subtitle_font(&small_font);
        display->set_brightness(cfg.brightness);
        if (!text_mode) {
            renderer->render_splash(fb, "Verta", "starting...");
            display->show_bitmap(fb);
        }
        ESP_LOGI(kTag, "display %s %dx%d", info.name, info.width, info.height);
    } else {
        ESP_LOGE(kTag, "display init failed (%s); running headless",
                 esp_err_to_name(derr));
        info = DisplayInfo{};
        renderer = std::make_unique<SubtitleRenderer>(font, info, cfg.max_lines, cfg.show_source);
        text_mode = true;
    }

    SubtitleOptions opt;
    opt.default_ttl_ms = cfg.ttl_ms;
    subs.set_options(opt);

    power.init(board_pins());
    power.update();
    button.init(board_pins().button);

    queue = xQueueCreate(kQueueDepth, sizeof(AppEvent*));
    if (!queue) {
        ESP_LOGE(kTag, "queue alloc failed");
        return;
    }

#if CONFIG_VTG_AUDIO_ENABLED
    audio = std::make_unique<AudioCapture>(board_pins(), CONFIG_VTG_AUDIO_SAMPLE_RATE,
                                           CONFIG_VTG_MIC_SHIFT);
    if (audio->start() != ESP_OK) audio.reset();
#endif

    splash_until = now_ms() + 1800;

    if (cfg.wifi_ssid.empty()) {
        provisioning = true;
        ESP_LOGW(kTag, "no wifi credentials -> provisioning");
        if (provisioning_start(store, CONFIG_VTG_DEVICE_NAME) != ESP_OK) {
            ESP_LOGE(kTag, "provisioning start failed");
        }
        if (display) {
            const auto lines = setup_lines();
            if (text_mode) {
                display->show_lines(lines);
            } else {
                renderer->render_status(fb, lines, "SETUP");
                display->show_bitmap(fb);
            }
        }
    } else {
        net = std::make_unique<NetService>(store, cfg);
        NetEvents events;
        events.on_message = [this](const Message& m) { post(m); };
        events.on_link_change = [this]() {
            Message dummy;
            post(dummy, true);
        };
        if (net->start(events) != ESP_OK) {
            ESP_LOGE(kTag, "net start failed");
            net.reset();
        } else {
            wifi_seen_ms = now_ms();
            // Same HTTP server also accepts firmware updates over Wi-Fi, and
            // hosts the settings page so the translation-server URI can be
            // changed from a browser without wiping NVS and re-pairing.
            if (ota_start(80) == ESP_OK) {
                settings_register_http(ota_server_handle(), store);
            }
        }
    }

    while (true) {
        AppEvent* ev = nullptr;
        if (xQueueReceive(queue, &ev, pdMS_TO_TICKS(50)) == pdPASS) {
            handle(ev);
            delete ev;
        }

        const uint32_t now = now_ms();
        subs.tick(now);

        switch (button.poll(now)) {
            case Button::Event::ShortPress:
                // While the screen saver is up, a short press pops an extra
                // firework right away.
                if (net && net->stats().ws && subs.visible(now).empty() &&
                    now - last_activity_ms > 3000) {
                    idle_anim.feed(now);
                } else {
                    toggle_status(now);
                }
                break;
            case Button::Event::LongPress:
                clear(now);
                break;
            default:
                break;
        }

        if (now - last_power_ms >= 5000) {
            last_power_ms = now;
            power.update();
            if (net) net->tick(power.percent());
        }

#if CONFIG_VTG_AUDIO_ENABLED && CONFIG_VTG_AUDIO_UPLINK
        send_audio();
#endif

        if (audio && now - last_audio_log >= 10000) {
            last_audio_log = now;
            const auto st = audio->stats();
            ESP_LOGI(kTag, "mic frames=%lu rms=%u voice=%d",
                     static_cast<unsigned long>(st.frames), static_cast<unsigned>(st.rms),
                     st.voice ? 1 : 0);
        }

        update_idle(now);

        const bool wifi_up = net && net->stats().wifi;
        if (wifi_up) wifi_seen_ms = now;

        // Confirm the running image only after ~10 s of uptime and, when Wi-Fi
        // is configured, a working station link: an image that cannot get
        // online stays PENDING_VERIFY and is rolled back on the next reset.
        if (!boot_confirmed && static_cast<int32_t>(now - boot_ms) > 10000 &&
            (!net || wifi_up)) {
            ota_boot_confirm();
            boot_confirmed = true;
        }

        // Fallback setup AP: manual requests from GET /ap, or automatic after
        // 20 s without a station connection (wrong password, router down, ...).
        switch (provisioning_take_ap_request()) {
            case ApRequest::Start:
                open_ap(ApState::Manual);
                break;
            case ApRequest::Stop:
                close_ap();
                break;
            case ApRequest::None:
                break;
        }
        if (net && ap_state == ApState::Off && !wifi_up &&
            static_cast<int32_t>(now - wifi_seen_ms) > 20000) {
            ESP_LOGW(kTag, "no wifi for 20 s, opening fallback setup AP");
            open_ap(ApState::WifiDown);
        } else if (ap_state == ApState::WifiDown && wifi_up) {
            close_ap();
        }

        if (status_showing && static_cast<int32_t>(now - status_until) >= 0) {
            status_showing = false;
            last_rev = 0;
        }

        if (provisioning) continue;
        if (status_showing) {
            if (status_dirty) {
                status_dirty = false;
                render_status(now);
            }
            continue;
        }
        if (static_cast<int32_t>(now - splash_until) < 0) continue;

        // A remote framebuffer stream (thin-client mode) owns the panel for a
        // few seconds after each tile; don't fight it with local rendering.
        if (remote_frame_ms != 0 && now - remote_frame_ms < 5000) continue;

        const uint32_t rev = subs.revision();
        if (rev != last_rev) {
            last_rev = rev;
            render_subtitles(now);
        } else if (net && net->stats().ws && subs.visible(now).empty() &&
                   now - idle_render_ms >= 400) {
            // Nothing changed but we are connected and idle: keep the screen
            // alive with the fireworks.  Without this the panel would stay frozen
            // because rendering was driven purely by subtitle revisions.
            idle_render_ms = now;
            set_dim(false);          // stable brightness: dim toggling reads as flicker
            render_subtitles(now);
        }
    }
}

void App::Impl::handle(AppEvent* ev) {
    if (!ev) return;
    last_activity_ms = now_ms();
    set_dim(false);
    if (ev->link) {
        status_dirty = true;
        return;
    }
    handle_message(ev->msg);
}

void App::Impl::handle_message(const Message& msg) {
    const uint32_t now = now_ms();
    switch (msg.type) {
        case MsgType::Subtitle:
            if (msg.is_final) {
                subs.on_final(msg.id, msg.text, msg.source_text, msg.ttl_ms, now);
            } else {
                subs.on_partial(msg.id, msg.text, msg.source_text, now);
            }
            break;
        case MsgType::Clear:
            subs.clear();
            remote_frame_ms = 0;
            break;
        case MsgType::Config:
            apply_config(msg);
            break;
        case MsgType::Frame:
            show_frame(msg);
            break;
        case MsgType::Error:
            ESP_LOGW(kTag, "server error: %s", msg.error.c_str());
            break;
        case MsgType::HelloAck:
            ESP_LOGI(kTag, "session hello ack seq=%lu",
                     static_cast<unsigned long>(msg.seq));
            break;
        default:
            break;
    }
}

void App::Impl::apply_config(const Message& msg) {
    bool changed = false;
    if (msg.has_brightness) {
        cfg.brightness = msg.brightness;
        display->set_brightness(cfg.brightness);
        changed = true;
    }
    if (msg.has_max_lines) {
        cfg.max_lines = msg.max_lines;
        renderer->set_max_lines(cfg.max_lines);
        changed = true;
    }
    if (msg.has_max_cells) {
        renderer->set_max_cells(msg.max_cells);
        changed = true;
    }
    if (msg.has_show_source) {
        cfg.show_source = msg.show_source;
        renderer->set_show_source(cfg.show_source);
        changed = true;
    }
    if (msg.has_ttl) {
        cfg.ttl_ms = msg.ttl;
        SubtitleOptions opt = subs.options();
        opt.default_ttl_ms = cfg.ttl_ms;
        subs.set_options(opt);
        changed = true;
    }
    if (changed) {
        // cfg is a copy made at boot, but the settings page writes NVS directly
        // (Wi-Fi / server URI).  Merge those back before persisting the whole
        // record, otherwise a later cfg message would revert them.
        const DeviceConfig stored = store.load();
        cfg.wifi_ssid = stored.wifi_ssid;
        cfg.wifi_pass = stored.wifi_pass;
        cfg.ws_uri = stored.ws_uri;
        store.save(cfg);
        last_rev = 0;
    }
}

void App::Impl::open_ap(ApState why) {
    if (ap_state != ApState::Off) return;
    if (provisioning_fallback_start(store, CONFIG_VTG_DEVICE_NAME) != ESP_OK) {
        ESP_LOGE(kTag, "fallback AP failed to start");
        return;
    }
    ap_state = why;
    status_showing = false;
    last_rev = 0;  // redraw -> setup page
    ESP_LOGW(kTag, "setup AP up (%s), http://192.168.4.1/",
             why == ApState::Manual ? "requested" : "wifi down");
}

void App::Impl::close_ap() {
    if (ap_state == ApState::Off) return;
    provisioning_fallback_stop();
    ap_state = ApState::Off;
    last_rev = 0;  // redraw -> subtitles
    ESP_LOGI(kTag, "setup AP closed");
}

void App::Impl::render_subtitles(uint32_t now) {
    if (!display) return;
    if (ap_state != ApState::Off) {
        // While the fallback AP is up, the panel tells the user where to go.
        const auto lines = setup_lines();
        if (text_mode) {
            display->show_lines(lines);
        } else {
            renderer->render_status(fb, lines, "SETUP");
            display->show_bitmap(fb);
        }
        return;
    }
    const auto entries = subs.visible(now);
    if (idle_was_active && (!entries.empty() || !net || !net->stats().ws)) {
        // leaving the screen saver: wipe the fireworks so they cannot sit behind the
        // subtitles, which is what happened before
        idle_was_active = false;
        display->set_scroll(false);
        fb.clear();
        display->show_bitmap(fb);
        idle_anim.reset();
    }
    if (entries.empty() && net && net->stats().ws) {
        // Connected but nothing to say: the panel scrolls the fish by itself,
        // so nothing is written per frame and the screen cannot flicker.
        if (now - last_activity_ms > 3000) {
            if (!idle_was_active) {
                idle_was_active = true;
                set_dim(false);
                display->set_scroll(false);   // software animation, no hw scroll
            }
            idle_anim.tick(now);
            if (text_mode) {
                display->show_lines({});
            } else {
                idle_anim.erase(fb);
                idle_anim.draw(fb);
                display->show_bitmap(fb);
            }
            return;
        }
    } else {
        last_activity_ms = now;
        idle_anim.reset();
    }
    if (text_mode) {
        display->show_lines(subtitle_lines());
        return;
    }
    renderer->render(fb, entries, now);
    display->show_bitmap(fb);
}

void App::Impl::render_status(uint32_t now) {
    (void)now;
    if (!display) return;
    if (text_mode) {
        display->show_lines(status_lines());
        return;
    }
    renderer->render_status(fb, status_lines(), "Verta");
    display->show_bitmap(fb);
}

void App::Impl::show_frame(const Message& msg) {
    if (!display || !info.bitmap) return;
    const size_t stride = (msg.fw + 7) / 8;
    const size_t len = stride * msg.fh;
    if (len == 0 || len > 8192) return;

    std::vector<uint8_t> tile(len);
    if (!rle_decode(msg.frame_rle.data(), msg.frame_rle.size(), tile.data(), tile.size())) {
        ESP_LOGW(kTag, "bad frame rle");
        return;
    }
    if (msg.fx == 0 && msg.fy == 0) fb.clear();
    fb.blit(msg.fx, msg.fy, msg.fw, msg.fh, tile.data(), stride);
    display->show_bitmap(fb);
    remote_frame_ms = now_ms();
    status_showing = false;
}

void App::Impl::toggle_status(uint32_t now) {
    status_showing = !status_showing;
    status_dirty = true;
    status_until = now + 6000;
    if (!status_showing) last_rev = 0;
}

void App::Impl::clear(uint32_t now) {
    (void)now;
    subs.clear();
    remote_frame_ms = 0;
    status_showing = false;
    last_rev = 0;
    if (display) {
        if (text_mode) {
            display->show_lines({});
        } else {
            if (info.bitmap) {
                fb.clear();
                display->show_bitmap(fb);
            }
        }
    }
}

void App::Impl::set_dim(bool on) {
    if (!display || dimmed == on) return;
    dimmed = on;
    const uint8_t level = on ? static_cast<uint8_t>(std::max<int>(8, cfg.brightness / 5))
                             : cfg.brightness;
    display->set_brightness(level);
}

void App::Impl::update_idle(uint32_t now) {
#if CONFIG_VTG_IDLE_DIM_SEC > 0
    if (status_showing) {
        set_dim(false);
        return;
    }
    if (!dimmed && (now - last_activity_ms) > (CONFIG_VTG_IDLE_DIM_SEC * 1000u)) {
        set_dim(true);
    }
#else
    (void)now;
#endif
}

void App::Impl::send_audio() {
    if (!audio || !net) return;
    int16_t pcm[320];
    // The loop runs every ~50 ms (800 samples at 16 kHz): drain the ring
    // instead of reading one 320-sample block per pass.
    for (int i = 0; i < 8; ++i) {
        const size_t n = audio->read(pcm, 320, 0);
        if (n == 0) return;
        if (!net->stats().ws) continue;

        UplinkHeader hdr = {};
        std::memcpy(hdr.magic, "VTG1", 4);
        hdr.seq = audio_seq++;
        hdr.samples = static_cast<uint16_t>(n);
        hdr.ts_ms = now_ms();

        uint8_t buf[sizeof(UplinkHeader) + sizeof(pcm)];
        std::memcpy(buf, &hdr, sizeof(hdr));
        std::memcpy(buf + sizeof(hdr), pcm, n * sizeof(int16_t));
        net->send_binary(buf, sizeof(hdr) + n * sizeof(int16_t));
    }
}

std::vector<std::string> App::Impl::subtitle_lines() const {
    LayoutOptions opt;
    opt.max_cells = static_cast<size_t>(renderer->max_cells());
    std::vector<std::string> lines;
    for (const auto& e : subs.visible(now_ms())) {
        if (cfg.show_source && !e.source_text.empty()) {
            for (auto& l : wrap_text(e.source_text, opt)) lines.push_back(std::move(l));
        }
        for (auto& l : wrap_text(e.text, opt)) lines.push_back(std::move(l));
    }
    const size_t keep = static_cast<size_t>(std::max(1, info.max_lines));
    if (lines.size() > keep) lines.erase(lines.begin(), lines.end() - static_cast<long>(keep));
    return lines;
}

std::vector<std::string> App::Impl::status_lines() const {
    std::vector<std::string> lines;
    const NetStats s = net ? net->stats() : NetStats{};
    char buf[64];

    std::snprintf(buf, sizeof(buf), "WiFi %s %d dBm", s.wifi ? "up" : "--", s.rssi);
    lines.emplace_back(buf);
    if (!s.ip.empty()) lines.emplace_back("IP " + s.ip);
    std::snprintf(buf, sizeof(buf), "Link %s", s.ws ? "ws" : (s.udp ? "udp" : "none"));
    lines.emplace_back(buf);
    const int pct = power.percent();
    if (pct >= 0) {
        std::snprintf(buf, sizeof(buf), "Bat %d%% %s", pct, power.low() ? "LOW" : "");
    } else {
        std::snprintf(buf, sizeof(buf), "Bat --");
    }
    lines.emplace_back(buf);
    lines.emplace_back("FW " VTG_FW_VERSION);
    return lines;
}

std::vector<std::string> App::Impl::setup_lines() const {
    std::vector<std::string> lines;
    const std::string id = store.device_id();
    const std::string suffix = id.size() >= 4 ? id.substr(id.size() - 4) : "0000";
    lines.emplace_back("AP " + std::string(CONFIG_VTG_DEVICE_NAME) + "-" + suffix);
    lines.emplace_back("Pass " + provisioning_ap_password(store.pin()));
    lines.emplace_back("Open 192.168.4.1");
    lines.emplace_back("PIN " + store.pin());
    return lines;
}

App::App() : impl_(std::make_unique<Impl>()) {}
App::~App() {
    if (impl_ && impl_->queue) vQueueDelete(impl_->queue);
}
void App::run() { impl_->run(); }

}  // namespace vtg
