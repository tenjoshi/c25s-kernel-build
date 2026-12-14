#include <linux/export.h>
#include <linux/compiler.h>

struct timer_list;
extern int timer_delete_sync(struct timer_list *timer);

int del_timer_sync(struct timer_list *timer)
{
	return timer_delete_sync(timer);
}
EXPORT_SYMBOL(del_timer_sync);
