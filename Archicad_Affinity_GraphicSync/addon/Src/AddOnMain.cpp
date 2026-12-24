#include "APIEnvir.h"
#include "ACAPinc.h"

#include "PublishCommand.hpp"
#include "ResourceIds.hpp"

static GSErrCode MenuCommandHandler (const API_MenuParams* menuParams)
{
	const short item = menuParams->menuItemRef.itemIndex;
	switch (menuParams->menuItemRef.menuResID) {
		case ID_ADDON_MENU:
			if (item == 1)
				GraphicSync::RunPublishCommand ();
			break;
		case ID_ADDON_MENU_FILES:
			if (item == 1)
				GraphicSync::OpenProjectFolder ();
			else if (item == 2)
				GraphicSync::OpenLastReport ();
			break;
		case ID_ADDON_MENU_HELP:
			if (item == 1)
				GraphicSync::ShowHelp ();
			break;
	}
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
	// MenuCode_UserDef: menu próprio na barra; o título é o primeiro texto de cada recurso.
	GSErrCode err = ACAPI_MenuItem_RegisterMenu (ID_ADDON_MENU, 0, MenuCode_UserDef, MenuFlag_Default);
	if (err == NoError)
		err = ACAPI_MenuItem_RegisterMenu (ID_ADDON_MENU_FILES, 0, MenuCode_UserDef, MenuFlag_SeparatorBefore);
	if (err == NoError)
		err = ACAPI_MenuItem_RegisterMenu (ID_ADDON_MENU_HELP, 0, MenuCode_UserDef, MenuFlag_SeparatorBefore);
	return err;
}


GSErrCode Initialize (void)
{
	GSErrCode err = ACAPI_MenuItem_InstallMenuHandler (ID_ADDON_MENU, MenuCommandHandler);
	if (err == NoError)
		err = ACAPI_MenuItem_InstallMenuHandler (ID_ADDON_MENU_FILES, MenuCommandHandler);
	if (err == NoError)
		err = ACAPI_MenuItem_InstallMenuHandler (ID_ADDON_MENU_HELP, MenuCommandHandler);
	return err;
}


GSErrCode FreeData (void)
{
	return NoError;
}
