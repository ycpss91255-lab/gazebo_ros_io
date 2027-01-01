#include <dlfcn.h>
#include <stdio.h>
#include <rmw/rmw.h>

static void report(const char *kind, const char *topic, const rmw_qos_profile_t *qos)
{
    if (qos->history == RMW_QOS_POLICY_HISTORY_KEEP_LAST)
        fprintf(stderr, "%s %s keep_last %zu\n", kind, topic, qos->depth);
    if (qos->history == RMW_QOS_POLICY_HISTORY_KEEP_LAST &&
        qos->reliability == RMW_QOS_POLICY_RELIABILITY_RELIABLE &&
        qos->durability == RMW_QOS_POLICY_DURABILITY_VOLATILE)
        fprintf(stderr, "%s %s reliable keep_last %zu volatile\n", kind, topic, qos->depth);
}

rmw_ret_t rmw_publisher_get_actual_qos(const rmw_publisher_t *pub, rmw_qos_profile_t *qos)
{
    __typeof__(&rmw_publisher_get_actual_qos) next = dlsym(RTLD_NEXT, "rmw_publisher_get_actual_qos");
    rmw_ret_t result = next(pub, qos);
    if (result == RMW_RET_OK)
        report("publisher", pub->topic_name, qos);
    return result;
}

rmw_ret_t rmw_subscription_get_actual_qos(const rmw_subscription_t *sub, rmw_qos_profile_t *qos)
{
    __typeof__(&rmw_subscription_get_actual_qos) next = dlsym(RTLD_NEXT, "rmw_subscription_get_actual_qos");
    rmw_ret_t result = next(sub, qos);
    if (result == RMW_RET_OK)
        report("subscription", sub->topic_name, qos);
    return result;
}
