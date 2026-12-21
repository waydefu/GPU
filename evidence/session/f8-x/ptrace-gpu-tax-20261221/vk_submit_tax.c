// vk_submit_tax.c — headless Vulkan probe: per-iteration wall time of driver round trips.
// Same source builds for bionic (Termux clang) and glibc (Ubuntu gcc). Loads libvulkan via dlopen,
// so the binary links only libc/libdl. No window, no present.
//
// Tests (each: 200 warm-up iterations, then N timed iterations, wall clock CLOCK_MONOTONIC):
//   T1 submit_empty : vkQueueSubmit(empty cmdbuf, fence) + vkWaitForFences + vkResetFences
//   T2 submit_fill  : same, cmdbuf = vkCmdFillBuffer over 16 MiB (real GPU work)
//   T3 alloc_free   : vkAllocateMemory(1 MiB) + vkFreeMemory
//   T4 pipelined    : 3 frames in flight; wait+reset fence[i%3], submit empty with fence[i%3]
//                     (reports ns per submit = total / N)
// Output: one "RESULT" line per test with median/p10/p90/mean in microseconds.
#define VK_NO_PROTOTYPES
#include <vulkan/vulkan.h>
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#define WARM 200
static PFN_vkGetInstanceProcAddr gipa;
#define IFN(n) PFN_##n n = (PFN_##n)gipa(inst, #n)
#define CK(x) do { VkResult r_ = (x); if (r_ != VK_SUCCESS) { fprintf(stderr, "FAIL %s = %d\n", #x, r_); exit(2); } } while (0)

static double now_us(void) {
    struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1e6 + t.tv_nsec / 1e3;
}
static int cmpd(const void *a, const void *b) {
    double x = *(const double *)a, y = *(const double *)b; return (x > y) - (x < y);
}
static void report(const char *label, const char *test, double *v, int n) {
    double sum = 0; for (int i = 0; i < n; i++) sum += v[i];
    qsort(v, n, sizeof *v, cmpd);
    printf("RESULT label=%s test=%s n=%d median_us=%.3f p10_us=%.3f p90_us=%.3f mean_us=%.3f\n",
           label, test, n, v[n / 2], v[n / 10], v[n * 9 / 10], sum / n);
    fflush(stdout);
}

int main(int argc, char **argv) {
    const char *label = argc > 1 ? argv[1] : "unlabeled";
    int N = argc > 2 ? atoi(argv[2]) : 3000;
    const char *lib = getenv("VK_PROBE_LIB") ? getenv("VK_PROBE_LIB") : "libvulkan.so.1";

    FILE *st = fopen("/proc/self/status", "r"); char line[256];
    while (st && fgets(line, sizeof line, st)) if (!strncmp(line, "TracerPid:", 10)) printf("INFO label=%s %s", label, line);
    if (st) fclose(st);

    {   // C1 control: open("/dev/null")+close is a path syscall PRoot must stop on; must show a tax.
        double *c = malloc(sizeof(double) * N);
        for (int i = 0; i < WARM + N; i++) {
            double a = now_us();
            FILE *fp = fopen("/dev/null", "r"); if (!fp) { fprintf(stderr, "FAIL fopen\n"); return 2; } fclose(fp);
            if (i >= WARM) c[i - WARM] = now_us() - a;
        }
        report(label, "ctl_open_close", c, N); free(c);
    }

    void *h = dlopen(lib, RTLD_NOW | RTLD_LOCAL);
    if (!h) { fprintf(stderr, "FAIL dlopen %s: %s\n", lib, dlerror()); return 2; }
    gipa = (PFN_vkGetInstanceProcAddr)dlsym(h, "vkGetInstanceProcAddr");
    VkInstance inst = VK_NULL_HANDLE;
    PFN_vkCreateInstance vkCreateInstance = (PFN_vkCreateInstance)gipa(NULL, "vkCreateInstance");
    VkApplicationInfo app = { .sType = VK_STRUCTURE_TYPE_APPLICATION_INFO, .apiVersion = VK_API_VERSION_1_2 };
    VkInstanceCreateInfo ici = { .sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO, .pApplicationInfo = &app };
    CK(vkCreateInstance(&ici, NULL, &inst));
    IFN(vkEnumeratePhysicalDevices); IFN(vkGetPhysicalDeviceProperties2); IFN(vkGetPhysicalDeviceQueueFamilyProperties);
    IFN(vkGetPhysicalDeviceMemoryProperties); IFN(vkCreateDevice); IFN(vkGetDeviceProcAddr);

    uint32_t npd = 1; VkPhysicalDevice pd;
    VkResult er = vkEnumeratePhysicalDevices(inst, &npd, &pd);
    if ((er != VK_SUCCESS && er != VK_INCOMPLETE) || npd == 0) { fprintf(stderr, "FAIL no physical device\n"); return 2; }
    VkPhysicalDeviceDriverProperties drv = { .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_DRIVER_PROPERTIES };
    VkPhysicalDeviceProperties2 p2 = { .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2, .pNext = &drv };
    vkGetPhysicalDeviceProperties2(pd, &p2);
    printf("INFO label=%s device=\"%s\" driver=\"%s\" driverInfo=\"%s\" api=%u.%u.%u lib=%s N=%d\n", label,
           p2.properties.deviceName, drv.driverName, drv.driverInfo,
           VK_API_VERSION_MAJOR(p2.properties.apiVersion), VK_API_VERSION_MINOR(p2.properties.apiVersion),
           VK_API_VERSION_PATCH(p2.properties.apiVersion), lib, N);

    uint32_t nq = 0; vkGetPhysicalDeviceQueueFamilyProperties(pd, &nq, NULL);
    VkQueueFamilyProperties qf[16]; if (nq > 16) nq = 16; vkGetPhysicalDeviceQueueFamilyProperties(pd, &nq, qf);
    uint32_t qfi = UINT32_MAX;
    for (uint32_t i = 0; i < nq; i++) if (qf[i].queueFlags & VK_QUEUE_GRAPHICS_BIT) { qfi = i; break; }
    if (qfi == UINT32_MAX) { fprintf(stderr, "FAIL no graphics queue\n"); return 2; }
    float prio = 1.0f;
    VkDeviceQueueCreateInfo qci = { .sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO, .queueFamilyIndex = qfi, .queueCount = 1, .pQueuePriorities = &prio };
    VkDeviceCreateInfo dci = { .sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO, .queueCreateInfoCount = 1, .pQueueCreateInfos = &qci };
    VkDevice dev; CK(vkCreateDevice(pd, &dci, NULL, &dev));
#define DFN(n) PFN_##n n = (PFN_##n)vkGetDeviceProcAddr(dev, #n)
    DFN(vkGetDeviceQueue); DFN(vkCreateCommandPool); DFN(vkAllocateCommandBuffers); DFN(vkBeginCommandBuffer);
    DFN(vkEndCommandBuffer); DFN(vkQueueSubmit); DFN(vkCreateFence); DFN(vkWaitForFences); DFN(vkResetFences);
    DFN(vkAllocateMemory); DFN(vkFreeMemory); DFN(vkCreateBuffer); DFN(vkGetBufferMemoryRequirements);
    DFN(vkBindBufferMemory); DFN(vkCmdFillBuffer); DFN(vkDeviceWaitIdle);
    VkQueue q; vkGetDeviceQueue(dev, qfi, 0, &q);

    VkCommandPoolCreateInfo cpi = { .sType = VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO, .queueFamilyIndex = qfi };
    VkCommandPool pool; CK(vkCreateCommandPool(dev, &cpi, NULL, &pool));
    VkCommandBuffer cb[2];
    VkCommandBufferAllocateInfo cai = { .sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO, .commandPool = pool, .level = VK_COMMAND_BUFFER_LEVEL_PRIMARY, .commandBufferCount = 2 };
    CK(vkAllocateCommandBuffers(dev, &cai, cb));
    VkCommandBufferBeginInfo bi = { .sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO, .flags = VK_COMMAND_BUFFER_USAGE_SIMULTANEOUS_USE_BIT };

    // 16 MiB device buffer for T2, and memory type index for T3.
    VkPhysicalDeviceMemoryProperties mp; vkGetPhysicalDeviceMemoryProperties(pd, &mp);
    const VkDeviceSize BUF = 16u << 20;
    VkBufferCreateInfo bci = { .sType = VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO, .size = BUF, .usage = VK_BUFFER_USAGE_TRANSFER_DST_BIT };
    VkBuffer buf; CK(vkCreateBuffer(dev, &bci, NULL, &buf));
    VkMemoryRequirements mr; vkGetBufferMemoryRequirements(dev, buf, &mr);
    uint32_t mti = UINT32_MAX;
    for (uint32_t i = 0; i < mp.memoryTypeCount; i++)
        if ((mr.memoryTypeBits & (1u << i)) && (mp.memoryTypes[i].propertyFlags & VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT)) { mti = i; break; }
    if (mti == UINT32_MAX) { fprintf(stderr, "FAIL no device-local type\n"); return 2; }
    VkMemoryAllocateInfo mai = { .sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, .allocationSize = mr.size, .memoryTypeIndex = mti };
    VkDeviceMemory bmem; CK(vkAllocateMemory(dev, &mai, NULL, &bmem)); CK(vkBindBufferMemory(dev, buf, bmem, 0));

    CK(vkBeginCommandBuffer(cb[0], &bi)); CK(vkEndCommandBuffer(cb[0]));                 // empty
    CK(vkBeginCommandBuffer(cb[1], &bi)); vkCmdFillBuffer(cb[1], buf, 0, BUF, 0x5a5a5a5au); CK(vkEndCommandBuffer(cb[1]));

    VkFenceCreateInfo fci = { .sType = VK_STRUCTURE_TYPE_FENCE_CREATE_INFO };
    VkFence f[3]; for (int i = 0; i < 3; i++) CK(vkCreateFence(dev, &fci, NULL, &f[i]));
    double *v = malloc(sizeof(double) * N);

    for (int t = 0; t < 2; t++) {
        VkSubmitInfo si = { .sType = VK_STRUCTURE_TYPE_SUBMIT_INFO, .commandBufferCount = 1, .pCommandBuffers = &cb[t] };
        for (int i = 0; i < WARM + N; i++) {
            double a = now_us();
            CK(vkQueueSubmit(q, 1, &si, f[0]));
            CK(vkWaitForFences(dev, 1, &f[0], VK_TRUE, UINT64_MAX));
            CK(vkResetFences(dev, 1, &f[0]));
            if (i >= WARM) v[i - WARM] = now_us() - a;
        }
        report(label, t == 0 ? "submit_empty" : "submit_fill", v, N);
    }

    VkMemoryAllocateInfo m1 = { .sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, .allocationSize = 1u << 20, .memoryTypeIndex = mti };
    for (int i = 0; i < WARM + N; i++) {
        VkDeviceMemory m; double a = now_us();
        CK(vkAllocateMemory(dev, &m1, NULL, &m)); vkFreeMemory(dev, m, NULL);
        if (i >= WARM) v[i - WARM] = now_us() - a;
    }
    report(label, "alloc_free", v, N);

    {   // T4 pipelined: 3 in flight, fences start signaled so the first waits return at once.
        VkFenceCreateInfo fs = { .sType = VK_STRUCTURE_TYPE_FENCE_CREATE_INFO, .flags = VK_FENCE_CREATE_SIGNALED_BIT };
        VkFence g[3]; for (int i = 0; i < 3; i++) CK(vkCreateFence(dev, &fs, NULL, &g[i]));
        VkSubmitInfo si = { .sType = VK_STRUCTURE_TYPE_SUBMIT_INFO, .commandBufferCount = 1, .pCommandBuffers = &cb[0] };
        double a = 0;
        for (int i = 0; i < WARM + N; i++) {
            if (i == WARM) a = now_us();
            CK(vkWaitForFences(dev, 1, &g[i % 3], VK_TRUE, UINT64_MAX));
            CK(vkResetFences(dev, 1, &g[i % 3]));
            CK(vkQueueSubmit(q, 1, &si, g[i % 3]));
        }
        CK(vkDeviceWaitIdle(dev));
        double per = (now_us() - a) / N;
        printf("RESULT label=%s test=pipelined n=%d per_submit_us=%.3f submits_per_s=%.0f\n", label, N, per, 1e6 / per);
    }
    printf("DONE label=%s\n", label);
    return 0;
}
