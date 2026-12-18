import java.lang.reflect.Constructor;
import java.lang.reflect.Method;
import java.util.Collections;
import java.util.List;

/**
 * CLI helper run via `adb shell CLASSPATH=/data/local/tmp/f8-audio-route.dex app_process /system/bin F8AudioRoute ...`
 * Uses official Android IAudioService APIs (com.android.shell holds MODIFY_AUDIO_ROUTING)
 * to inspect and switch STRATEGY_MEDIA preferred/non-default output devices.
 */
public class F8AudioRoute {
    private static final int ROLE_OUTPUT = 2;

    private static Object getAudioService() throws Exception {
        Class<?> sm = Class.forName("android.os.ServiceManager");
        Method getService = sm.getMethod("getService", String.class);
        Object binder = getService.invoke(null, "audio");
        if (binder == null) {
            throw new IllegalStateException("ServiceManager.getService(\"audio\") returned null");
        }
        Class<?> stub = Class.forName("android.media.IAudioService$Stub");
        Class<?> ibinder = Class.forName("android.os.IBinder");
        Method asInterface = stub.getMethod("asInterface", ibinder);
        return asInterface.invoke(null, binder);
    }

    private static int findMediaStrategyId(Object audioService) throws Exception {
        // Android 16 and earlier: getAudioProductStrategies(); Android 17 (SDK 37) added a boolean parameter.
        // Try the old form first, then the new one with false and true, and use the first that names a media strategy.
        List<List<?>> candidates = new java.util.ArrayList<>();
        try {
            candidates.add((List<?>) audioService.getClass().getMethod("getAudioProductStrategies").invoke(audioService));
        } catch (NoSuchMethodException e) {
            Method m = audioService.getClass().getMethod("getAudioProductStrategies", boolean.class);
            candidates.add((List<?>) m.invoke(audioService, false));
            candidates.add((List<?>) m.invoke(audioService, true));
        }
        for (List<?> strategies : candidates) {
            int id = mediaStrategyIn(strategies);
            if (id >= 0) return id;
        }
        return 5; // standard STRATEGY_MEDIA fallback
    }

    private static int mediaStrategyIn(List<?> strategies) throws Exception {
        if (strategies != null) {
            // Build AudioAttributes for USAGE_MEDIA (1)
            Class<?> aaBuilderCls = Class.forName("android.media.AudioAttributes$Builder");
            Object builder = aaBuilderCls.getConstructor().newInstance();
            aaBuilderCls.getMethod("setUsage", int.class).invoke(builder, 1); // USAGE_MEDIA
            Object mediaAttrs = aaBuilderCls.getMethod("build").invoke(builder);
            Class<?> aaCls = Class.forName("android.media.AudioAttributes");
            for (Object s : strategies) {
                Method supports = s.getClass().getMethod("supportsAudioAttributes", aaCls);
                Boolean ok = (Boolean) supports.invoke(s, mediaAttrs);
                if (Boolean.TRUE.equals(ok)) {
                    return (Integer) s.getClass().getMethod("getId").invoke(s);
                }
            }
        }
        return -1;
    }

    private static Object makeDeviceAttributes(int role, int type, String address) throws Exception {
        Class<?> adaCls = Class.forName("android.media.AudioDeviceAttributes");
        Constructor<?> ctor = adaCls.getConstructor(int.class, int.class, String.class);
        return ctor.newInstance(role, type, address == null ? "" : address);
    }

    private static Object makeMediaAudioAttributes() throws Exception {
        Class<?> aaBuilderCls = Class.forName("android.media.AudioAttributes$Builder");
        Object builder = aaBuilderCls.getConstructor().newInstance();
        aaBuilderCls.getMethod("setUsage", int.class).invoke(builder, 1); // USAGE_MEDIA
        return aaBuilderCls.getMethod("build").invoke(builder);
    }

    private static void printList(String label, List<?> items) {
        System.out.println(label + ":");
        if (items == null || items.isEmpty()) {
            System.out.println("  (none)");
            return;
        }
        for (Object item : items) {
            System.out.println("  " + item);
        }
    }

    public static void main(String[] args) throws Exception {
        if (args.length == 0) {
            System.err.println("Usage: F8AudioRoute status | set <sdkType> <addr> | clear | nondefault <sdkType> <addr> | clear-nondefault <sdkType> <addr>");
            System.exit(2);
        }

        Object svc = getAudioService();
        int strat = findMediaStrategyId(svc);
        String cmd = args[0];

        if ("status".equals(cmd)) {
            System.out.println("media_strategy_id=" + strat);
            List<?> pref = (List<?>) svc.getClass()
                .getMethod("getPreferredDevicesForStrategy", int.class)
                .invoke(svc, strat);
            printList("preferred", pref);

            List<?> nonDef = (List<?>) svc.getClass()
                .getMethod("getNonDefaultDevicesForStrategy", int.class)
                .invoke(svc, strat);
            printList("nondefault", nonDef);

            Class<?> aaCls = Class.forName("android.media.AudioAttributes");
            List<?> active = (List<?>) svc.getClass()
                .getMethod("getDevicesForAttributes", aaCls)
                .invoke(svc, makeMediaAudioAttributes());
            printList("active_for_media", active);
            return;
        }

        if ("clear".equals(cmd)) {
            int rc = (Integer) svc.getClass()
                .getMethod("removePreferredDevicesForStrategy", int.class)
                .invoke(svc, strat);
            System.out.println("removePreferredDevicesForStrategy(strat=" + strat + ") rc=" + rc);
            System.exit(rc == 0 ? 0 : 1);
        }

        if ("set".equals(cmd)) {
            if (args.length < 2) {
                System.err.println("Usage: F8AudioRoute set <sdkType> [addr]");
                System.exit(2);
            }
            int type = Integer.parseInt(args[1]);
            String addr = args.length >= 3 ? args[2] : "";
            Object dev = makeDeviceAttributes(ROLE_OUTPUT, type, addr);
            int rc = (Integer) svc.getClass()
                .getMethod("setPreferredDevicesForStrategy", int.class, List.class)
                .invoke(svc, strat, Collections.singletonList(dev));
            System.out.println("setPreferredDevicesForStrategy(strat=" + strat + ", dev=" + dev + ") rc=" + rc);
            System.exit(rc == 0 ? 0 : 1);
        }

        if ("nondefault".equals(cmd) || "clear-nondefault".equals(cmd)) {
            if (args.length < 2) {
                System.err.println("Usage: F8AudioRoute " + cmd + " <sdkType> [addr]");
                System.exit(2);
            }
            int type = Integer.parseInt(args[1]);
            String addr = args.length >= 3 ? args[2] : "";
            Object dev = makeDeviceAttributes(ROLE_OUTPUT, type, addr);
            Class<?> adaCls = Class.forName("android.media.AudioDeviceAttributes");
            String methodName = "nondefault".equals(cmd)
                ? "setDeviceAsNonDefaultForStrategy"
                : "removeDeviceAsNonDefaultForStrategy";
            int rc = (Integer) svc.getClass()
                .getMethod(methodName, int.class, adaCls)
                .invoke(svc, strat, dev);
            System.out.println(methodName + "(strat=" + strat + ", dev=" + dev + ") rc=" + rc);
            System.exit(rc == 0 ? 0 : 1);
        }

        System.err.println("Unknown command: " + cmd);
        System.exit(2);
    }
}
