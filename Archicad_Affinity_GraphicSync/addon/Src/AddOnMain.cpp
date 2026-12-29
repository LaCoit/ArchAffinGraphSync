#include "APIEnvir.h"
#include "ACAPinc.h"

#include "PublishCommand.hpp"
#include "ResourceIds.hpp"

// Um recurso por opção: com várias no mesmo recurso, o Archicad cria um submenu.
static const struct {
	short		resourceId;
	GSFlags		flags;
	void		(*run) ();
} MenuItems[] = {
	{ ID_ADDON_MENU,		MenuFlag_Default,			GraphicSync::RunPublishCommand },
	{ ID_ADDON_MENU_FOLDER,	MenuFlag_SeparatorBefore,	GraphicSync::OpenProjectFolder },
	{ ID_ADDON_MENU_REPORT,	MenuFlag_Default,			GraphicSync::OpenLastReport },
	{ ID_ADDON_MENU_HELP,	MenuFlag_SeparatorBefore,	GraphicSync::ShowHelp },
	{ ID_ADDON_MENU_UPDATE,	MenuFlag_Default,			GraphicSync::SearchUpdates }
};


static GSErrCode MenuCommandHandler (const API_MenuParams* menuParams)
{
	for (const auto& item : MenuItems) {
		if (menuParams->menuItemRef.menuResID == item.resourceId)
			item.run ();
	}
	return NoError;
}


static GSErrCode ProjectEventHandler (API_NotifyEventID event, Int32 /*param*/)
{
	GraphicSync::RememberArchicad (event != APINotify_Close);
	return NoError;
}


API_AddonType CheckEnvironment (API_EnvirParams* envir)
{
	RSGetIndString (&envir->addOnInfo.name, ID_ADDON_INFO, 1, ACAPI_GetOwnResModule ());
	RSGetIndString (&envir->addOnInfo.description, ID_ADDON_INFO, 2, ACAPI_GetOwnResModule ());
	return APIAddon_Preload;		// para deixar sempre escrito que projeto está aberto
}


GSErrCode RegisterInterface (void)
{
	// MenuCode_UserDef: menu próprio na barra; o título é o primeiro texto de cada recurso.
	GSErrCode err = NoError;
	for (const auto& item : MenuItems) {
		if (err == NoError)
			err = ACAPI_MenuItem_RegisterMenu (item.resourceId, 0, MenuCode_UserDef, item.flags);
	}
	return err;
}


GSErrCode Initialize (void)
{
	GSErrCode err = NoError;
	for (const auto& item : MenuItems) {
		if (err == NoError)
			err = ACAPI_MenuItem_InstallMenuHandler (item.resourceId, MenuCommandHandler);
	}
	// Só serve para reabrir o projeto depois de uma atualização: se falhar, o resto funciona na mesma.
	ACAPI_ProjectOperation_CatchProjectEvent (APINotify_New | APINotify_NewAndReset | APINotify_Open | APINotify_Save | APINotify_Close,
											  ProjectEventHandler);
	GraphicSync::RememberArchicad (true);
	return err;
}


GSErrCode FreeData (void)
{
	return NoError;
}
