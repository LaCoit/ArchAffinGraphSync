#include "APIEnvir.h"
#include "ACAPinc.h"

#include "PublishCommand.hpp"
#include "ResourceIds.hpp"

static GSErrCode MenuCommandHandler (const API_MenuParams* menuParams)
{
	if (menuParams->menuItemRef.menuResID == ID_ADDON_MENU && menuParams->menuItemRef.itemIndex == 1)
		GraphicSync::RunPublishCommand ();
	return NoError;
}


API_AddonType CheckEnvironment (API_EnvirParams* envir)
{
	RSGetIndString (&envir->addOnInfo.name, ID_ADDON_INFO, 1, ACAPI_GetOwnResModule ());
	RSGetIndString (&envir->addOnInfo.description, ID_ADDON_INFO, 2, ACAPI_GetOwnResModule ());
	return APIAddon_Normal;
}


GSErrCode RegisterInterface (void)
{
	return ACAPI_MenuItem_RegisterMenu (ID_ADDON_MENU, 0, MenuCode_Tools, MenuFlag_Default);
}


GSErrCode Initialize (void)
{
	return ACAPI_MenuItem_InstallMenuHandler (ID_ADDON_MENU, MenuCommandHandler);
}


GSErrCode FreeData (void)
{
	return NoError;
}
