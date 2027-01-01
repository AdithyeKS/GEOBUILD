from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from core.models import (
    AgentProfile,
    AgentReview,
    DemoLegalRecord,
    Enquiry,
    HazardLayer,
    LandPlot,
    PlotCluster,
    PlotGeoAnalysis,
    PlotHazardCheck,
    PlotImage,
    PlotSuitabilityResult,
    SuitabilityRule,
    User,
)


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("username", "email", "role", "phone", "is_active")
    list_filter = ("role", "is_active")
    fieldsets = BaseUserAdmin.fieldsets + (("GeoBuild Role", {"fields": ("role", "phone")}),)


admin.site.register(AgentProfile)
admin.site.register(AgentReview)
admin.site.register(LandPlot)
admin.site.register(PlotImage)
admin.site.register(DemoLegalRecord)
admin.site.register(PlotCluster)
admin.site.register(PlotGeoAnalysis)
admin.site.register(HazardLayer)
admin.site.register(PlotHazardCheck)
admin.site.register(SuitabilityRule)
admin.site.register(PlotSuitabilityResult)
admin.site.register(Enquiry)
