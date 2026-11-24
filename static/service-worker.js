
self.addEventListener("push", event => {

    let data = {};

    if (event.data) {
        try {
            data = event.data.json();
        } catch {
            data = {
                title: "PostureMonitor",
                body: event.data.text()
            };
        }
    }

    event.waitUntil(

        self.registration.showNotification(
            data.title || "PostureMonitor",
            {
                body: data.body || "Controlla la tua postura.",
                icon: "/static/icon.png",
                badge: "/static/icon.png",
                tag: "postura-scorretta",
                requireInteraction: true
            }
        )

    );

});


self.addEventListener("notificationclick", event => {

    event.notification.close();

    event.waitUntil(
        clients.openWindow("/")
    );

});
