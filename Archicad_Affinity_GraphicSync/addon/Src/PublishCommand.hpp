#pragma once

namespace GraphicSync {

// Comandos do menu "Graphic Sync". Tratam e mostram todos os erros; nunca lançam.
void RunPublishCommand ();
void OpenProjectFolder ();
void OpenLastReport ();
void ShowHelp ();
void SearchUpdates ();

// Diz ao programa onde estão este Archicad, este Add-On e o projeto aberto, para os poder fechar, trocar e reabrir.
void RememberArchicad (bool projectIsOpen) noexcept;

}
