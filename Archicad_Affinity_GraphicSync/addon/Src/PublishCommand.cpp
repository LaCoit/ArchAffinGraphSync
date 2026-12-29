#include "APIEnvir.h"
#include "ACAPinc.h"

#include "Win32Interface.hpp"
#include <shellapi.h>

#include "DGModule.hpp"
#include "Location.hpp"

#include "Core/JobContract.hpp"
#include "Core/Staging.hpp"
#include "PublishCommand.hpp"
#include "PublishDialog.hpp"

#include <cmath>
#include <cstdio>
#include <set>
#include <stdexcept>
#include <string>
#include <vector>

namespace fs = std::filesystem;

namespace GraphicSync {

namespace {

const char ArchicadVersion[] = "30";
#ifndef GS_ADDON_STAMP
#define GS_ADDON_STAMP "sem-marca"
#endif
// O código de que este Add-On foi compilado. O programa procura isto no .apx para saber se é o dele.
const char AddOnStamp[] = "GraphicSync-AddOn-" GS_ADDON_STAMP;
const char ReportFileName[] = "addon-ultima-execucao.txt";

// Utilizador desistiu: termina sem mostrar erro.
struct Cancelled {};


// A licença DEMO não deixa gravar PDFs, mas serve para confirmar que Layouts são identificados.
bool IsDemo ()
{
	return (ACAPI_Licensing_GetProtectionMode () & APIPROT_DEMO_MASK) != 0;
}


// --- Conversões e mensagens ------------------------------------------------------------------------------------------

GS::UniString FromUtf8 (const std::string& text)
{
	return GS::UniString (text.c_str (), CC_UTF8);
}

GS::UniString FromApiName (const char* name)
{
	return IsUtf8 (name) ? GS::UniString (name, CC_UTF8) : GS::UniString (name);
}

std::string ToUtf8 (const GS::UniString& text)
{
	return std::string (text.ToCStr (0, MaxUSize, CC_UTF8).Get ());
}

std::string ToGuidText (const API_Guid& guid)
{
	return NormalizeGuid (ToUtf8 (APIGuidToString (guid)));
}

std::string ErrorText (const std::string& what, GSErrCode err)
{
	return what + " (erro " + std::to_string (err) + ")";
}

void Require (GSErrCode err, const std::string& what)
{
	if (err != NoError)
		throw std::runtime_error (ErrorText (what, err));
}

void ShowMessage (short type, const std::string& title, const std::string& text)
{
	DGAlert (type, FromUtf8 ("Graphic Sync"), FromUtf8 (title), FromUtf8 (text), FromUtf8 ("OK"));
}

bool Ask (short type, const std::string& title, const std::string& text, const std::string& yes)
{
	return DGAlert (type, FromUtf8 ("Graphic Sync"), FromUtf8 (title), FromUtf8 (text), FromUtf8 (yes), FromUtf8 ("Cancelar")) == DG_OK;
}

std::string BulletList (const std::vector<std::string>& lines, size_t maxLines = 12)
{
	std::string text;
	for (size_t i = 0; i < lines.size () && i < maxLines; ++i)
		text += "- " + lines[i] + "\n";
	if (lines.size () > maxLines)
		text += "- ... e mais " + std::to_string (lines.size () - maxLines) + " (ver " + ReportFileName + ")\n";
	return text;
}


// --- Registo da execução ---------------------------------------------------------------------------------------------
// Guarda os valores devolvidos pela API, para se poder confirmar no Archicad o que hoje é só hipótese.

class Report {
public:
	void Add (const std::string& line)
	{
		text += line + "\n";
	}

	void Save (const fs::path& projectDirectory) const noexcept
	{
		try {
			fs::create_directory (projectDirectory);		// o registo é mais útil quando o comando falha logo na primeira vez
			WriteFileAtomically (projectDirectory / ReportFileName, text);
		} catch (...) {
			// o registo é só diagnóstico: não pode estragar o resultado do comando
		}
	}

private:
	std::string text;
};


// --- Projeto e Publisher Set -----------------------------------------------------------------------------------------

fs::path GetSavedProjectFile ()
{
	API_ProjectInfo projectInfo;
	Require (ACAPI_ProjectOperation_Project (&projectInfo), "Não há projeto aberto");
	if (projectInfo.teamwork)
		throw std::runtime_error ("Projetos Teamwork ainda não são suportados.");
	if (projectInfo.untitled || projectInfo.location == nullptr)
		throw std::runtime_error ("Guarde primeiro o projeto (.pln).");

	GS::UniString path;
	Require (projectInfo.location->ToPath (&path), "Não foi possível obter o caminho do projeto");
	return PathFromUtf8 (ToUtf8 (path));
}


std::vector<API_NavigatorSet> GetPublisherSets ()
{
	Int32 setCount = 0;
	Require (ACAPI_Navigator_GetNavigatorSetNum (&setCount), "Não foi possível listar os Publisher Sets");

	std::vector<API_NavigatorSet> sets;
	for (Int32 i = 0; i < setCount; ++i) {
		API_NavigatorSet set = {};
		set.mapId = API_PublisherSets;
		Int32 index = i;
		Require (ACAPI_Navigator_GetNavigatorSet (&set, &index), "Não foi possível ler um Publisher Set");
		sets.push_back (set);
	}
	if (sets.empty ())
		throw std::runtime_error ("Este projeto não tem nenhum Publisher Set.\n\nCrie um no Publisher, com qualquer nome, e junte-lhe Layouts em formato PDF.");
	return sets;
}


// Pasta de destino guardada no set, para o registo: publicar para a pasta do job não a deve mudar.
std::string OutputPathOf (Int32 setIndex)
{
	API_NavigatorSet set = {};
	set.mapId = API_PublisherSets;
	set.wantsExtraInfo = true;
	GS::UniString text;
	if (ACAPI_Navigator_GetNavigatorSet (&set, &setIndex) == NoError && set.path != nullptr)
		set.path->ToPath (&text);
	delete set.path;
	delete set.host;
	delete set.dirName;
	delete set.twFileServerPath;
	return ToUtf8 (text);
}


// --- Itens do Publisher → Layouts ------------------------------------------------------------------------------------

struct LayoutItem {
	API_Guid			publisherItem = APINULLGuid;
	API_DatabaseUnId	database = {};
	PublishedLayout		data;

	std::string Label () const
	{
		return data.sourceLayoutId.empty () ? data.sourceLayoutName : data.sourceLayoutId + " " + data.sourceLayoutName;
	}
};


std::vector<std::string> GetAllLayoutGuids ()
{
	GS::Array<API_DatabaseUnId> databases;
	Require (ACAPI_Database_GetLayoutDatabases (nullptr, &databases), "Não foi possível listar os Layouts do projeto");
	std::vector<std::string> guids;
	for (const API_DatabaseUnId& database : databases)
		guids.push_back (ToGuidText (database.elemSetId));
	return guids;
}


std::string LayoutGuidOf (const API_NavigatorItem& item)
{
	return item.db.typeID == APIWind_LayoutID ? ToGuidText (item.db.databaseUnId.elemSetId) : std::string ();
}


// O GUID do Layout é o da sua base de dados (API_DatabaseUnId), nunca o do item do Navigator nem o do Publisher.
// É lido por duas vias, que têm de concordar: o db do próprio item e o db do item de origem (sourceGuid).
ResolvedLayout ResolvePublisherItem (const API_NavigatorItem& item, const std::vector<std::string>& knownLayouts, Report& report)
{
	const std::string direct = LayoutGuidOf (item);

	std::string viaSource;
	GSErrCode sourceErr = NoError;
	if (item.sourceGuid != APINULLGuid) {
		API_NavigatorItem source = {};
		source.mapId = API_LayoutMap;
		sourceErr = ACAPI_Navigator_GetNavigatorItem (&item.sourceGuid, &source);
		if (sourceErr == NoError)
			viaSource = LayoutGuidOf (source);
	}

	const ResolvedLayout resolved = ResolveLayout (direct, viaSource, knownLayouts);
	report.Add ("item \"" + ToUtf8 (GS::UniString (item.uName)) + "\""
		+ " guid=" + ToGuidText (item.guid)
		+ " itemType=" + std::to_string (static_cast<int> (item.itemType))
		+ " db.typeID=" + std::to_string (static_cast<int> (item.db.typeID))
		+ " layout(db)=" + direct
		+ " sourceGuid=" + ToGuidText (item.sourceGuid)
		+ " layout(source)=" + viaSource
		+ " erroSource=" + std::to_string (sourceErr)
		+ " mimeType=\"" + ToUtf8 (GS::UniString (item.mimeType)) + "\""
		+ " resultado=" + std::to_string (static_cast<int> (resolved.status)));
	return resolved;
}


void ReadLayoutData (LayoutItem& layout, Report& report)
{
	API_LayoutInfo info = {};
	const GSErrCode err = ACAPI_Navigator_GetLayoutSets (&info, &layout.database);
	delete info.customData;
	info.customData = nullptr;
	Require (err, "Não foi possível ler o tamanho de um Layout");
	layout.data.pageWidthMm = info.sizeX;
	layout.data.pageHeightMm = info.sizeY;

	API_DatabaseInfo database = {};
	database.typeID = APIWind_LayoutID;
	database.databaseUnId = layout.database;
	Require (ACAPI_Window_GetDatabaseInfo (&database), "Não foi possível ler o ID de um Layout");
	layout.data.sourceLayoutId = ToUtf8 (GS::UniString (database.ref));
	layout.data.sourceLayoutName = LayoutNameWithoutId (ToUtf8 (GS::UniString (info.layoutName)), layout.data.sourceLayoutId);
	if (layout.data.sourceLayoutName.empty ())
		layout.data.sourceLayoutName = layout.data.sourceLayoutId.empty () ? "Sem nome" : layout.data.sourceLayoutId;

	report.Add ("layout " + layout.data.sourceLayoutGuid + " \"" + layout.Label () + "\" "
		+ FormatMillimetres (info.sizeX) + "x" + FormatMillimetres (info.sizeY) + " mm, layoutPageNumber=" + std::to_string (info.layoutPageNumber));
}


void CollectLayouts (const API_Guid& parent, const std::vector<std::string>& knownLayouts, std::set<std::string>& seen,
					 std::vector<LayoutItem>& layouts, std::vector<std::string>& ignored, std::vector<std::string>& notPdf, Report& report)
{
	API_NavigatorItem parentItem = {};
	parentItem.guid = parent;
	parentItem.mapId = API_PublisherSets;
	GS::Array<API_NavigatorItem> children;
	Require (ACAPI_Navigator_GetNavigatorChildrenItems (&parentItem, &children), "Não foi possível ler os itens do Publisher Set");

	for (const API_NavigatorItem& item : children) {
		const std::string name = ToUtf8 (GS::UniString (item.uName));
		const ResolvedLayout resolved = ResolvePublisherItem (item, knownLayouts, report);

		if (resolved.status == LayoutResolution::NotALayout) {
			Int32 childCount = 0;
			API_NavigatorItem self = {};
			self.guid = item.guid;
			self.mapId = API_PublisherSets;
			const GSErrCode err = ACAPI_Navigator_GetNavigatorChildNum (&self, &childCount);
			if (err == NoError && childCount > 0)
				CollectLayouts (item.guid, knownLayouts, seen, layouts, ignored, notPdf, report);
			else if (item.itemType != API_FolderNavItem && item.itemType != API_SubSetNavItem)
				ignored.push_back (name + ": não é um Layout");
			continue;
		}
		if (resolved.status != LayoutResolution::Resolved) {
			ignored.push_back (name + ": não foi possível identificar o Layout com segurança");
			continue;
		}
		if (!seen.insert (resolved.layoutGuid).second) {
			ignored.push_back (name + ": Layout repetido no Publisher Set");
			continue;
		}

		LayoutItem layout;
		layout.publisherItem = item.guid;
		layout.database.elemSetId = APIGuidFromString (resolved.layoutGuid.c_str ());
		layout.data.sourceLayoutGuid = resolved.layoutGuid;
		layout.data.publisherItemGuid = ToGuidText (item.guid);
		ReadLayoutData (layout, report);
		layouts.push_back (layout);

		GS::UniString mimeType (item.mimeType);
		mimeType.SetToLowerCase ();
		if (!mimeType.IsEmpty () && !mimeType.Contains ("pdf"))
			notPdf.push_back (layout.Label ());
	}
}


// --- Drawings --------------------------------------------------------------------------------------------------------

// Repõe a base de dados ativa ao sair, mesmo com exceções.
class CurrentDatabaseGuard {
public:
	CurrentDatabaseGuard ()
	{
		Require (ACAPI_Database_GetCurrentDatabase (&original), "Não foi possível ler a base de dados ativa");
	}
	~CurrentDatabaseGuard ()
	{
		ACAPI_Database_ChangeCurrentDatabase (&original);
	}
	CurrentDatabaseGuard (const CurrentDatabaseGuard&) = delete;
	CurrentDatabaseGuard& operator= (const CurrentDatabaseGuard&) = delete;

private:
	API_DatabaseInfo original = {};
};


// Nome e moldura dos desenhos do Layout ativo, para o motor os agrupar. Falhar aqui não impede a publicação.
void ReadDrawings (LayoutItem& layout, Report& report)
{
	API_DatabaseInfo current = {};
	if (ACAPI_Database_GetCurrentDatabase (&current) != NoError || ToGuidText (current.databaseUnId.elemSetId) != ToGuidText (layout.database.elemSetId)) {
		report.Add ("vistas por ler, a folha não abriu: " + layout.Label ());
		return;		// a folha não abriu: os desenhos que aqui estão são de outra
	}
	GS::Array<API_Guid> drawings;
	if (ACAPI_Element_GetElemList (API_DrawingID, &drawings) != NoError)
		return;
	for (API_Guid guid : drawings) {
		API_Element element = {};
		element.header.guid = guid;
		if (ACAPI_Element_Get (&element) != NoError)
			continue;
		Int32 status = -1;
		if (ACAPI_Drawing_CheckDrawingStatus (&guid, &status) == APIERR_BADINDEX)
			continue;		// do Master Layout: faz parte do carimbo

		std::string name;
		API_DrawingLinkInfo link = {};
		if (ACAPI_Drawing_GetDrawingLink (&guid, &link) == NoError) {
			name = ToUtf8 (FromApiName (link.name));
			delete link.linkPath;
			if (link.viewPath != nullptr)
				BMKillPtr (&link.viewPath);
		}
		const API_Box& box = element.drawing.bounds;
		const auto usable = [] (double metres) { return std::isfinite (metres) && std::abs (metres) < 1000.0; };
		if (!usable (box.xMin) || !usable (box.xMax) || !usable (box.yMin) || !usable (box.yMax)) {
			report.Add ("vista " + ToGuidText (guid) + " sem moldura utilizável: \"" + name + "\"");
			continue;
		}
		PlacedDrawing drawing;
		drawing.guid = ToGuidText (guid);
		drawing.name = name;
		// Em metros, com a origem no canto inferior esquerdo da folha, sem contar as margens (TESTED no 30).
		drawing.left = box.xMin * 1000.0;
		drawing.right = box.xMax * 1000.0;
		drawing.top = layout.data.pageHeightMm - box.yMax * 1000.0;
		drawing.bottom = layout.data.pageHeightMm - box.yMin * 1000.0;
		report.Add ("vista " + drawing.guid + " em \"" + layout.Label () + "\": \"" + name + "\" " + FormatMillimetres (drawing.left) + " "
			+ FormatMillimetres (drawing.top) + " " + FormatMillimetres (drawing.right) + " " + FormatMillimetres (drawing.bottom) + " mm");
		layout.data.drawings.push_back (drawing);
	}
}


// Atualiza os Drawings de um Layout que não estejam confirmados como atuais e devolve um aviso (vazio se não houver nada a dizer).
std::string UpdateDrawings (const LayoutItem& layout, Report& report)
{
	API_DatabaseInfo database = {};
	database.typeID = APIWind_LayoutID;
	database.databaseUnId = layout.database;
	GSErrCode err = ACAPI_Database_ChangeCurrentDatabase (&database);
	if (err != NoError)
		return ErrorText (layout.Label () + ": não foi possível verificar os Drawings", err);

	GS::Array<API_Guid> drawings;
	err = ACAPI_Element_GetElemList (API_DrawingID, &drawings);
	if (err != NoError)
		return ErrorText (layout.Label () + ": não foi possível listar os Drawings", err);

	// Estado documentado: 1 = atualizado, 0 = modificado, -1 = outro. No Archicad 30 real, um projeto acabado de abrir
	// devolve -1 em todos: também se mandam atualizar, porque não há garantia de que o desenho seja o atual.
	GS::Array<API_Guid> stale;
	size_t unreadable = 0;
	for (API_Guid drawing : drawings) {
		Int32 status = -1;
		err = ACAPI_Drawing_CheckDrawingStatus (&drawing, &status);
		report.Add ("drawing " + ToGuidText (drawing) + " em \"" + layout.Label () + "\" estado=" + std::to_string (status) + " erro=" + std::to_string (err));
		if (err == APIERR_BADINDEX)
			continue;		// documentado: Drawing do Master Layout, sem estado próprio
		if (err != NoError)
			++unreadable;
		else if (status != 1)
			stale.Push (drawing);
	}

	size_t notUpdated = unreadable;
	if (!stale.IsEmpty ()) {
		err = ACAPI_Drawing_Update_Drawings (stale);
		report.Add ("atualizar " + std::to_string (stale.GetSize ()) + " drawing(s): erro=" + std::to_string (err));
		const bool updateFailed = err != NoError;
		for (API_Guid drawing : stale) {
			Int32 status = -1;
			err = ACAPI_Drawing_CheckDrawingStatus (&drawing, &status);
			report.Add ("  depois: " + ToGuidText (drawing) + " estado=" + std::to_string (status) + " erro=" + std::to_string (err));
			// Um -1 depois de uma atualização sem erro não diz que o desenho é antigo: fica só no registo.
			if (updateFailed || err != NoError || status == 0)
				++notUpdated;
		}
	}

	if (notUpdated == 0)
		return {};
	return layout.Label () + ": " + std::to_string (notUpdated) + " Drawing(s) por atualizar";
}


// --- Publicação ------------------------------------------------------------------------------------------------------

// Publica um único item numa pasta só dele: o PDF que lá aparecer é, sem dúvida, o deste Layout.
void PublishLayout (const API_NavigatorSet& publisherSet, LayoutItem& layout, const fs::path& jobDirectory, size_t index, Report& report)
{
	const fs::path itemDirectory = jobDirectory / ("item_" + std::to_string (index + 1));
	fs::create_directory (itemDirectory);

	fs::path nativePath = itemDirectory;
	nativePath.make_preferred ();
	const auto nativeText = nativePath.u8string ();
	IO::Location location (FromUtf8 (std::string (nativeText.begin (), nativeText.end ())));

	// O exemplo Navigator_Test do DevKit usa o rootGuid do set e os GUIDs dos itens do Publisher.
	API_PublishPars pars = {};
	pars.guid = publisherSet.rootGuid;
	pars.path = &location;
	GS::Array<API_Guid> selectedLinks;
	selectedLinks.Push (layout.publisherItem);

	const GSErrCode err = ACAPI_ProjectOperation_Publish (&pars, &selectedLinks);
	report.Add ("publicar \"" + layout.Label () + "\": erro=" + std::to_string (err));
	for (const fs::directory_entry& entry : fs::recursive_directory_iterator (itemDirectory))
		report.Add ("  ficheiro: " + PathToUtf8 (fs::relative (entry.path (), itemDirectory)));

	if (err == APIERR_CANCEL)
		throw Cancelled ();
	Require (err, "O Archicad não conseguiu publicar");
	// O Archicad devolve NoError mesmo quando o utilizador cancela ou a licença não deixa gravar.
	if (fs::is_empty (itemDirectory))
		throw std::runtime_error ("o Archicad não gravou nenhum ficheiro");
	layout.data.outputFile = AdoptSinglePdf (jobDirectory, itemDirectory, layout.data.sourceLayoutGuid);
}


fs::path UserDirectory ()
{
	wchar_t user[MAX_PATH] = {};
	const DWORD length = GetEnvironmentVariableW (L"USERPROFILE", user, MAX_PATH);
	return length > 0 && length < MAX_PATH ? fs::path (user) : fs::path ();
}


// Pasta do projeto. Só pergunta se já houver uma com o mesmo nome, de outro .pln.
ProjectPlace ChooseProjectPlace (const fs::path& plnFile)
{
	ProjectPlace place = LocateProject (UserDirectory (), plnFile);
	if (place.otherPln.empty ())
		return place;
	const std::string stored = ReadProjectId (place.directory, place.identity).id;
	if (stored.empty ())
		return place;		// ficheiro estragado: GetProjectId explica
	const short answer = DGAlert (DG_WARNING, FromUtf8 ("Graphic Sync"), FromUtf8 ("É o mesmo projeto?"),
		FromUtf8 ("Já há um projeto com este nome, feito a partir de:\n" + place.otherPln + "\n\nSe só mudou o ficheiro de sítio ou de nome, é o mesmo."),
		FromUtf8 ("É o mesmo"), FromUtf8 ("Cancelar"), FromUtf8 ("É outro projeto"));
	if (answer == 1)
		WriteProjectId (place.directory, stored, place.identity);
	else if (answer == 3) {
		place.directory = place.alternative;
		place.identity = place.hubIdentity;
	}
	else
		throw Cancelled ();
	return place;
}


// Devolve o ID do projeto, criando-o na primeira vez.
std::string GetProjectId (const ProjectPlace& place)
{
	const ProjectId stored = ReadProjectId (place.directory, place.identity);
	if (stored.status == ProjectIdStatus::Invalid)
		throw std::runtime_error ("O ficheiro addon-project-id.txt, na pasta do projeto, está ocupado ou estragado. Tente outra vez daqui a pouco; se continuar, reponha-o de uma cópia de segurança: um ID novo faria o motor tratar este projeto como outro.");
	if (stored.status == ProjectIdStatus::SamePln)
		return stored.id;
	const std::string id = stored.id.empty () ? ToGuidText (GSGuid2APIGuid (GS::Guid (GS::Guid::GenerateGuid))) : stored.id;
	WriteProjectId (place.directory, id, place.identity);
	return id;
}


// O programa tranca o primeiro byte de .aberto enquanto está a correr.
bool IsProgramRunning (const fs::path& user)
{
	const HANDLE file = CreateFileW ((user / "GraphicSync" / ".aberto").c_str (), GENERIC_READ | GENERIC_WRITE,
									 FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
	if (file == INVALID_HANDLE_VALUE)
		return false;
	const bool free = LockFile (file, 0, 0, 1, 0) != FALSE;
	if (free)
		UnlockFile (file, 0, 0, 1, 0);
	CloseHandle (file);
	return !free;
}


// Abre o programa se estiver fechado. Falso se não se conseguir.
bool StartProgram (const fs::path& user)
{
	if (IsProgramRunning (user))
		return true;
	const fs::path program = ReadProgramPath (user);
	if (program.empty ())
		return false;
	const HINSTANCE result = ShellExecuteW (nullptr, L"open", program.c_str (), nullptr, program.parent_path ().c_str (), SW_SHOWNOACTIVATE);
	return reinterpret_cast<INT_PTR> (result) > 32;
}


void PublishAll (const fs::path& plnFile, const ProjectPlace& place, Report& report)
{
	const fs::path& projectDirectory = place.directory;
	report.Add ("projeto: " + PathToUtf8 (plnFile));
	report.Add (AddOnStamp);

	const std::vector<API_NavigatorSet> sets = GetPublisherSets ();
	const std::vector<std::string> knownLayouts = GetAllLayoutGuids ();
	const Choice last = ReadChoice (projectDirectory);
	size_t selected = 0;
	std::vector<GS::UniString> names;
	for (size_t i = 0; i < sets.size (); ++i) {
		names.push_back (FromApiName (sets[i].name));
		if (ToGuidText (sets[i].guid) == last.setGuid)
			selected = i;
	}

	std::vector<LayoutItem> layouts;
	const auto readSheets = [&] (size_t index, GS::UniString& note) {
		std::set<std::string> seen;
		std::vector<std::string> ignored, notPdf;
		std::string text;
		layouts.clear ();
		try {
			CollectLayouts (sets[index].rootGuid, knownLayouts, seen, layouts, ignored, notPdf, report);
		} catch (const std::exception& e) {
			layouts.clear ();
			text = ErrorMessage (e) + "\n";
		}
		if (layouts.empty () && text.empty ())
			text += "Este set não tem Layouts. Escolha outro.\n";
		if (!ignored.empty ())
			text += "Ficam de fora " + std::to_string (ignored.size ()) + " item(ns) que não são Layouts ou estão repetidos.\n";
		if (!notPdf.empty ())
			text += "ATENÇÃO: " + std::to_string (notPdf.size ()) + " folha(s) não estão em formato PDF neste set.\n";
		if (IsDemo ())
			text += "ATENÇÃO: o modo DEMO não deixa gravar PDFs.\n";
		note = FromUtf8 (text);

		std::vector<SheetRow> rows;
		for (const LayoutItem& layout : layouts)
			rows.push_back ({ FromUtf8 (layout.Label ()), layouts.size () == 1 || last.layoutGuids.count (layout.data.sourceLayoutGuid) > 0 });
		return rows;
	};

	// Na primeira vez, começa num set que tenha Layouts.
	if (last.setGuid.empty ()) {
		GS::UniString ignoredNote;
		for (size_t i = 0; i < sets.size (); ++i) {
			if (!readSheets (i, ignoredNote).empty ()) {
				selected = i;
				break;
			}
		}
	}

	{
		PublishDialog dialog (names, selected, readSheets);
		if (!dialog.Invoke ())
			throw Cancelled ();
		selected = dialog.SelectedSet ();
		std::vector<LayoutItem> chosen;
		for (size_t index : dialog.TickedSheets ())
			chosen.push_back (layouts[index]);
		layouts = chosen;
	}
	if (layouts.empty ())
		throw Cancelled ();
	const API_NavigatorSet publisherSet = sets[selected];
	report.Add ("publisher set: guid=" + ToGuidText (publisherSet.guid) + " rootGuid=" + ToGuidText (publisherSet.rootGuid)
				+ " escolhidas=" + std::to_string (layouts.size ()));
	report.Add ("destino do set antes: " + OutputPathOf (static_cast<Int32> (selected)));
	Choice choice;
	choice.setGuid = ToGuidText (publisherSet.guid);
	for (const LayoutItem& layout : layouts)
		choice.layoutGuids.insert (layout.data.sourceLayoutGuid);
	WriteChoice (projectDirectory, choice);

	Job job;
	job.projectId = GetProjectId (place);
	job.jobId = ToGuidText (GSGuid2APIGuid (GS::Guid (GS::Guid::GenerateGuid)));
	job.archicadVersion = ArchicadVersion;
	job.publisherSetGuid = ToGuidText (publisherSet.guid);
	job.projectDirectory = PathToUtf8 (projectDirectory);
	report.Add ("job: " + job.jobId);

	std::vector<std::string> drawingWarnings;
	{
		CurrentDatabaseGuard restoreDatabase;
		for (LayoutItem& layout : layouts) {
			const std::string warning = UpdateDrawings (layout, report);
			ReadDrawings (layout, report);
			if (!warning.empty ())
				drawingWarnings.push_back (warning);
		}
	}
	if (!drawingWarnings.empty ()
		&& !Ask (DG_WARNING, "Há Drawings por atualizar", BulletList (drawingWarnings) + "\nO PDF pode sair com desenhos antigos. Publicar mesmo assim?", "Publicar"))
		throw Cancelled ();

	const fs::path jobDirectory = CreateJobDirectory (projectDirectory, job.jobId);
	std::vector<std::string> failed;
	try {
		job.stagingDirectory = PathToUtf8 (jobDirectory);
		for (size_t i = 0; i < layouts.size (); ++i) {
			try {
				PublishLayout (publisherSet, layouts[i], jobDirectory, i, report);
				job.publishedLayouts.push_back (layouts[i].data);
			} catch (const std::exception& e) {
				failed.push_back (layouts[i].Label () + ": " + ErrorMessage (e));
				report.Add ("FALHOU: " + failed.back ());
				// Só à primeira falha: se a causa for geral (cancelar, licença), evita repetir o erro em todos os Layouts.
				if (failed.size () == 1 && i + 1 < layouts.size ()
					&& !Ask (DG_WARNING, "Um Layout não foi publicado", failed.back () + ".\n\nContinuar com os restantes " + std::to_string (layouts.size () - i - 1)
							 + "? Se parar, não é criado nenhum job.", "Continuar"))
					throw Cancelled ();
			}
		}
		if (job.publishedLayouts.empty ())
			throw std::runtime_error ("Nenhum Layout foi publicado.\n\n" + BulletList (failed, 5));

		const std::vector<std::string> problems = ValidateJob (job);
		if (!problems.empty ())
			throw std::runtime_error ("O job ficou inválido e não foi entregue.\n\n" + BulletList (problems));

		// Último passo: enquanto job.json não existir, o motor não tem nada para processar.
		WriteFileAtomically (jobDirectory / "job.json", SerializeJob (job));
	} catch (...) {
		RemoveJobDirectory (projectDirectory, job.jobId);
		throw;
	}

	report.Add ("destino do set depois: " + OutputPathOf (static_cast<Int32> (selected)));

	std::string result = "Agora, no Affinity, execute o script Graphic Sync.\n";
	try {
		const fs::path user = UserDirectory ();
		AnnounceProject (user, projectDirectory, job.jobId);
		if (!StartProgram (user))
			result += "\nAbra o programa Graphic Sync: não está aberto e não sei onde está.\n";
	} catch (const std::exception& e) {
		// A publicação está feita; só falta o programa saber dela.
		report.Add (std::string ("aviso ao programa falhou: ") + ErrorMessage (e));
		result = "Abra o programa Graphic Sync e largue em cima dele esta pasta:\n" + PathToUtf8 (projectDirectory) + "\n";
	}
	if (!failed.empty ())
		result += "\nNÃO foram publicados:\n" + BulletList (failed, 5);
	if (!drawingWarnings.empty ())
		result += "\nPublicados com avisos de Drawings:\n" + BulletList (drawingWarnings, 5);
	report.Add ("job.json escrito com " + std::to_string (job.publishedLayouts.size ()) + " Layout(s)");
	ShowMessage (failed.empty () && drawingWarnings.empty () ? DG_INFORMATION : DG_WARNING,
				 std::to_string (job.publishedLayouts.size ()) + " de " + std::to_string (layouts.size ()) + " Layout(s) publicado(s)", result);
}

}


void RunPublishCommand ()
{
	Report report;
	fs::path projectDirectory;
	std::string error;
	try {
		const fs::path plnFile = GetSavedProjectFile ();
		const ProjectPlace place = ChooseProjectPlace (plnFile);
		projectDirectory = place.directory;
		fs::create_directories (projectDirectory.parent_path ());
		PublishAll (plnFile, place, report);
	} catch (const Cancelled&) {
		report.Add ("cancelado pelo utilizador");
	} catch (const std::exception& e) {
		error = ErrorMessage (e);
	} catch (const GS::Exception& e) {
		error = "Erro interno do Archicad: " + ToUtf8 (e.GetMessage ());
	} catch (...) {
		error = "Erro desconhecido.";
	}

	if (!error.empty ()) {
		report.Add ("ERRO: " + error);
		ShowMessage (DG_ERROR, "Não foi possível publicar", error);
	}
	if (!projectDirectory.empty ())
		report.Save (projectDirectory);
}


namespace {

void OpenInWindows (const fs::path& path)
{
	const HINSTANCE result = ShellExecuteW (nullptr, L"open", path.c_str (), nullptr, nullptr, SW_SHOWNORMAL);
	if (reinterpret_cast<INT_PTR> (result) <= 32)		// documentado: 32 ou menos é erro
		throw std::runtime_error ("O Windows não conseguiu abrir:\n" + PathToUtf8 (path));
}


// Abre <pasta do projeto>/<fileName>, ou a própria pasta se fileName for vazio.
void OpenInProject (const char* fileName) noexcept
{
	std::string error;
	try {
		const ProjectPlace place = LocateProject (UserDirectory (), GetSavedProjectFile ());
		if (!place.otherPln.empty ())
			throw std::runtime_error ("Este projeto ainda não foi publicado com o Graphic Sync.");
		fs::path path = place.directory;
		if (*fileName != 0)
			path /= fileName;
		if (!fs::exists (path))
			throw std::runtime_error ("Este projeto ainda não foi publicado com o Graphic Sync.");
		OpenInWindows (path.make_preferred ());
	} catch (const std::exception& e) {
		error = ErrorMessage (e);
	} catch (...) {
		error = "Erro desconhecido.";
	}
	if (!error.empty ())
		ShowMessage (DG_ERROR, "Não foi possível abrir", error);
}

}


void OpenProjectFolder ()
{
	OpenInProject ("");
}


void OpenLastReport ()
{
	OpenInProject (ReportFileName);
}


void ShowHelp ()
{
	ShowMessage (DG_INFORMATION, "Como usar",
				 std::string ("1. Tenha os Layouts num Publisher Set, com qualquer nome, em formato PDF.\n"
				 "2. Guarde o projeto e escolha Enviar folhas para o Affinity.\n"
				 "3. Escolha o set e as folhas. O programa Graphic Sync abre sozinho, se já tiver sido aberto uma vez.\n"
				 "4. No Affinity, execute o script Graphic Sync.\n\n"
				 "Instruções: https://github.com/LaCoit/ArchAffinGraphSync")
				 + (IsDemo () ? "\n\nO Archicad está em modo DEMO: identifica os Layouts, mas não deixa gravar PDFs." : ""));
}


void SearchUpdates ()
{
	std::string error;
	try {
		const fs::path user = UserDirectory ();
		RememberArchicad (true);
		AnnounceSearch (user);
		if (!StartProgram (user))
			error = "Não encontrei o programa Graphic Sync. Abra o GraphicSync.exe uma vez e tente de novo.";
	} catch (const std::exception& e) {
		error = ErrorMessage (e);
	} catch (...) {
		error = "Erro desconhecido.";
	}
	if (!error.empty ())
		ShowMessage (DG_ERROR, "Não foi possível procurar atualizações", error);
}


void RememberArchicad (bool projectIsOpen) noexcept
{
	try {
		fs::path project;
		if (projectIsOpen) {
			try {
				project = GetSavedProjectFile ();
			} catch (...) {
				// sem projeto, por guardar ou Teamwork: reabre-se só o Archicad
			}
		}
		const auto pathOf = [] (HMODULE module) {
			std::wstring path (32768, L'\0');
			path.resize (GetModuleFileNameW (module, path.data (), static_cast<DWORD> (path.size ())));
			return fs::path (path);
		};
		HMODULE own = nullptr;
		GetModuleHandleExW (GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
							reinterpret_cast<LPCWSTR> (&AddOnStamp), &own);
		WriteArchicadState (UserDirectory (), GetCurrentProcessId (), pathOf (nullptr), own != nullptr ? pathOf (own) : fs::path (), project);
	} catch (...) {
		// só serve para as atualizações: não pode incomodar quem está a trabalhar
	}
}

}
