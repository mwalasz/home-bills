# Installation guide

It takes about ten minutes. There are two ways to install:

- [From the Marketplace](#install-from-the-marketplace), which also tells you about new
  versions. It needs Home Assistant 2026.11 or newer.
- [By hand](#1-download-the-integration), by copying one folder into Home Assistant.

- [Before you start](#before-you-start)
- [Install from the Marketplace](#install-from-the-marketplace)
- [1. Download the integration](#1-download-the-integration)
- [2. Copy it to Home Assistant](#2-copy-it-to-home-assistant)
- [3. Restart Home Assistant](#3-restart-home-assistant)
- [4. Add the integration](#4-add-the-integration)
- [5. Upload your first bill](#5-upload-your-first-bill)
- [Update](#update)
- [Install updates automatically](#install-updates-automatically)
- [Remove](#remove)
- [If something does not work](#if-something-does-not-work)

## Before you start

You need:

- **Home Assistant 2026.10 or newer.** You see the version in **Settings > About**. Use
  2026.12.2 or newer if you can, because it [fixes critical security
  problems](https://www.home-assistant.io/blog/2026/12/11/critical-security-update-in-home-assistant-2026-12-2/)
  in Home Assistant itself.
- **An administrator account** in Home Assistant.
- **An internet connection for the first start.** Home Assistant downloads one library
  (`pypdfium2`, for reading PDF files). Reading bills works offline after that.

Make a backup first, in **Settings > System > Backups**.

## Install from the Marketplace

The Marketplace is built into Home Assistant 2026.11 and newer, and replaces HACS.

1. Go to **Settings > Marketplace**. On your first visit, read the warning and accept it.
2. Connect GitHub when asked. You need a free account, and approve the connection on GitHub.
3. Select **Add from link**, and enter `https://github.com/mwalasz/home-bills`.
4. Open **Home Bills** and install it.
5. Restart Home Assistant, and go on with [step 4](#4-add-the-integration).

If you copied the folder by hand before, follow the same steps. The Marketplace replaces the
folder, and your bills and settings stay.

On Home Assistant 2026.10 with HACS, add the same address in HACS under **Custom
repositories**, with the type **Integration**.

## 1. Download the integration

1. Open the [latest release](https://github.com/mwalasz/home-bills/releases/latest).
2. Under **Assets**, download `home-bills-` followed by the version and `.zip`. The
   **Source code** files work too, but also contain the tests.
3. Unpack the file on your computer.

In the unpacked folder, find `custom_components/utility_bills`. This is the only folder
that Home Assistant needs. It is called `utility_bills` because that was the first name of the
integration, and keeping it keeps the bills of everyone who updates.

## 2. Copy it to Home Assistant

The folder goes into `custom_components` in the configuration folder, which is the one
that holds `configuration.yaml`. The result must look like this:

```text
configuration.yaml
custom_components/
└── utility_bills/
    ├── __init__.py
    ├── manifest.json
    ├── frontend/
    ├── translations/
    └── ...
```

If there is no `custom_components` folder yet, create it.

### Home Assistant Operating System

This is what runs on Home Assistant Green and Yellow, and on most Raspberry Pi and virtual
machine setups. Copy the folder over your network with the **Samba share** app (apps were
called add-ons before):

1. Go to **Settings > Apps > Install app**, and install **Samba share**.
2. On its **Configuration** tab, choose a username and a password, and save.
3. On its **Info** tab, select **Start**.
4. On your computer, open the address of Home Assistant:
   - Windows: type `\\homeassistant.local` in the address bar of File Explorer.
   - macOS: in Finder, select **Go > Connect to Server** and type
     `smb://homeassistant.local`.
   - Linux: type `smb://homeassistant.local` in the address bar of the file manager.

   If the name is not found, use the IP address from **Settings > System > Network**.
5. Sign in with the username and password from step 2, and open the `config` folder.
6. Copy `utility_bills` into `custom_components`.

You can stop the app when you are done.

### Home Assistant Container (Docker)

Run the commands on the machine that runs Docker. They use `homeassistant` as the name of
the container; `docker ps` shows the name of yours.

First check that `/config` is stored outside the container. Without that, your bills are
lost when the container is recreated, for example during an update:

```bash
docker inspect -f '{{range .Mounts}}{{if eq .Destination "/config"}}{{.Source}}{{end}}{{end}}' homeassistant
```

This prints a folder on your machine, or the path of a Docker volume. If it prints nothing,
copy your current configuration out, and then add `/your/folder:/config` as a volume to
your `docker run` command or Compose file and recreate the container:

```bash
mkdir -p /your/folder
docker cp homeassistant:/config/. /your/folder
```

Then, in the unpacked folder from step 1, copy the integration into the container and
restart it:

```bash
docker exec homeassistant mkdir -p /config/custom_components
docker cp custom_components/utility_bills homeassistant:/config/custom_components/
docker restart homeassistant
```

This includes the restart, so go on with [step 4](#4-add-the-integration).

## 3. Restart Home Assistant

Go to **Settings > System**, select the power icon in the top right corner, and select
**Restart Home Assistant**. A quick reload is not enough.

## 4. Add the integration

1. Go to **Settings > Devices & services > Add integration**.
2. Search for **Home Bills**, select it, and confirm.
3. **Bills** appears in the sidebar.

Then open the integration, select the gear icon, and check two choices:

<img src="images/options.png" width="700" alt="Settings of the integration">

- **Only administrators can see bills** is on. Turn it off to share the page with everyone
  who has an account. The cost sensors are visible to everyone either way.
- **What to keep of an uploaded file** is a copy with personal details hidden. You can
  preselect the original or no file instead.

Leave the AI Task entity empty to keep reading bills on your own devices.

## 5. Upload your first bill

1. Open **Bills** and select **Upload bills**. You can choose several PDF files or photos.
2. Compare the fields with the bill, and correct what is wrong or missing.
3. Check the black areas on the preview, which hide personal details, and cover barcodes and
   QR codes yourself. Under **File** you can keep the original or no file instead.
4. Select **Confirm and save**. Only now does the bill count in the statistics.

![A bill next to the fields read from it, with personal details blacked out](images/check.png)

<sub>The bill in this picture is made up.</sub>

Reading a photo takes a few seconds on a computer and can take longer on a phone. Keep the
page open until it is done.

## Update

If you installed from the Marketplace, new versions appear in **Settings > Updates**. The
Marketplace looks for them every 48 hours. Install the update, and restart Home Assistant
when it asks you to.

If you installed by hand:

1. Download the new version, as in step 1. The [changelog](../CHANGELOG.md) lists what is
   new.
2. Delete `custom_components/utility_bills` in the configuration folder, and copy the new
   folder in its place. Do not touch the other `utility_bills` folder, which is directly in
   the configuration folder: it holds your bills.
3. Restart Home Assistant.

On Docker, delete the old folder with
`docker exec homeassistant rm -r /config/custom_components/utility_bills`, and then use the
same `docker cp` and `docker restart` commands as in step 2.

## Install updates automatically

This works only for an installation from the Marketplace. Go to **Settings > Automations &
scenes**, create an automation, select **Edit in YAML** in its menu, and paste:

```yaml
alias: Update Home Bills at night
triggers:
  - trigger: time
    at: "04:00:00"
conditions:
  - condition: state
    entity_id: update.home_bills
    state: "on"
actions:
  - action: update.install
    target:
      entity_id: update.home_bills
  - action: homeassistant.restart
```

The new version works only after a restart, so this restarts Home Assistant on the nights
when there is an update. New versions are then installed before you have read what
changed.

Check the name of the update entity in **Settings > Devices & services > Entities**. If you
installed before version 0.3.1, it is `update.utility_bills`.

## Remove

1. Go to **Settings > Devices & services > Home Bills**, open the three dots menu of the
   entry, and select **Delete**.
2. Uninstall **Home Bills** in the Marketplace, or delete `custom_components/utility_bills`
   if you installed by hand. Then restart Home Assistant.

Your bills stay. To delete them for good, also delete the `utility_bills` folder and the
file `.storage/utility_bills` in the configuration folder. Backups can still contain them.

## If something does not work

**Home Bills is not in the list of integrations.** Check that `manifest.json` is exactly
at `custom_components/utility_bills/manifest.json`, without another folder in between, and
that you restarted Home Assistant. Then reload the page in the browser with Ctrl+F5
(Cmd+Shift+R on a Mac).

**Adding the integration fails, or it shows an error.** Look in **Settings > System >
Logs** for `utility_bills`. If the log says that requirements could not be installed, Home
Assistant had no internet connection: restart it when the connection works. If the log
mentions `recorder`, your `configuration.yaml` has neither `default_config:` nor
`recorder:`. Add one of them, because the statistics are stored by the recorder.

**The log warns about a custom integration that has not been tested by Home Assistant.**
This is normal. Home Assistant writes it for every custom integration.

**Bills is not in the sidebar.** Check that you are signed in as an administrator, or turn
off **Only administrators can see bills**.

**The fields of a bill are empty or wrong.** Correct them by hand, and the bill counts as
usual. For a photo, try again in even light, with the whole page flat and in focus. A PDF
from the provider's website always reads better than a photo.

**A PDF is refused.** It may be protected with a password. Save a copy without the password
and upload that one.
