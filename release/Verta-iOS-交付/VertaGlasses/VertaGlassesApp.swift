import SwiftUI

@main
struct VertaGlassesApp: App {
    @StateObject private var model = AppModel()

    var body: some Scene {
        WindowGroup {
            ContentView(model: model)
                .onOpenURL { url in
                    model.handleURL(url)
                }
        }
    }
}
