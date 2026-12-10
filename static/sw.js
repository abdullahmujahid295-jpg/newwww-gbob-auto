self.addEventListener("push", event => {
  let payload = {};
  try {
    payload = event.data ? event.data.json() : {};
  } catch (error) {
    payload = { title: "GBOB notification", body: "You have a new update." };
  }
  event.waitUntil(self.registration.showNotification(payload.title || "GBOB", {
    body: payload.body || "",
    icon: "/icon.svg",
    data: { link: payload.link || "/" },
  }));
});

self.addEventListener("notificationclick", event => {
  event.notification.close();
  event.waitUntil((async () => {
    const target = new URL(event.notification.data?.link || "/?view=notifications", self.location.origin);
    if (target.origin !== self.location.origin) {
      target.href = new URL("/?view=notifications", self.location.origin).href;
    } else if (target.pathname !== "/") {
      const view = target.pathname.replace(/^\/+|\/+$/g, "");
      target.pathname = "/";
      target.searchParams.set("view", view === "inbox" ? "inbox" : view);
    }
    const windows = await clients.matchAll({ type: "window", includeUncontrolled: true });
    for (const client of windows) {
      if (new URL(client.url).origin === self.location.origin) {
        await client.navigate(target.href);
        return client.focus();
      }
    }
    return clients.openWindow(target.href);
  })());
});
