require 'xcodeproj'
require 'fileutils'

root = File.expand_path(File.dirname(__FILE__))
path = File.join(root, 'VertaGlasses.xcodeproj')
FileUtils.rm_rf(path)
project = Xcodeproj::Project.new(path)
target = project.new_target(:application, 'VertaGlasses', :ios, '17.0')
group = project.main_group.new_group('VertaGlasses', 'VertaGlasses')

Dir.glob(File.join(root, 'VertaGlasses', '*.swift')).sort.each do |file|
  ref = group.new_file(File.basename(file))
  target.add_file_references([ref])
end

assets = group.new_file('Assets.xcassets')
target.add_resources([assets])

target.build_configurations.each do |config|
  s = config.build_settings
  s['INFOPLIST_FILE'] = 'VertaGlasses/Info.plist'
  s['PRODUCT_BUNDLE_IDENTIFIER'] = 'com.verta.glasses'
  s['PRODUCT_NAME'] = 'VertaGlasses'
  s['SWIFT_VERSION'] = '5.0'
  s['TARGETED_DEVICE_FAMILY'] = '1'
  s['GENERATE_INFOPLIST_FILE'] = 'NO'
  s['IPHONEOS_DEPLOYMENT_TARGET'] = '17.0'
  s['ENABLE_USER_SCRIPT_SANDBOXING'] = 'NO'
  s['ASSETCATALOG_COMPILER_APPICON_NAME'] = 'AppIcon'
end

project.save
puts "project written: #{path}"

# shared scheme (needed for -scheme / -derivedDataPath)
scheme_dir = File.join(path, 'xcshareddata', 'xcschemes')
FileUtils.mkdir_p(scheme_dir)
uuid = target.uuid
scheme = <<~XML
  <?xml version="1.0" encoding="UTF-8"?>
  <Scheme LastUpgradeVersion="1600" version="1.7">
    <BuildAction parallelizeBuildables="YES" buildImplicitDependencies="YES">
      <BuildActionEntries>
        <BuildActionEntry buildForTesting="YES" buildForRunning="YES" buildForProfiling="YES" buildForArchiving="YES" buildForAnalyzing="YES">
          <BuildableReference BuildableIdentifier="primary" BlueprintIdentifier="#{uuid}" BuildableName="VertaGlasses.app" BlueprintName="VertaGlasses" ReferencedContainer="container:VertaGlasses.xcodeproj"/>
        </BuildActionEntry>
      </BuildActionEntries>
    </BuildAction>
    <TestAction buildConfiguration="Debug" selectedDebuggerIdentifier="Xcode.DebuggerFoundation.Debugger.LLDB" selectedLauncherIdentifier="Xcode.DebuggerFoundation.Launcher.LLDB" shouldUseLaunchSchemeArgsEnv="YES"/>
    <LaunchAction buildConfiguration="Debug" selectedDebuggerIdentifier="Xcode.DebuggerFoundation.Debugger.LLDB" selectedLauncherIdentifier="Xcode.DebuggerFoundation.Launcher.LLDB" launchStyle="0" useCustomWorkingDirectory="NO" ignoresPersistentStateOnLaunch="NO" debugDocumentVersioning="YES" debugServiceExtension="internal" allowLocationSimulation="YES">
      <BuildableProductRunnable runnableDebuggingMode="0">
        <BuildableReference BuildableIdentifier="primary" BlueprintIdentifier="#{uuid}" BuildableName="VertaGlasses.app" BlueprintName="VertaGlasses" ReferencedContainer="container:VertaGlasses.xcodeproj"/>
      </BuildableProductRunnable>
    </LaunchAction>
    <ProfileAction buildConfiguration="Release" shouldUseLaunchSchemeArgsEnv="YES" savedToolIdentifier="" useCustomWorkingDirectory="NO" debugDocumentVersioning="YES"/>
    <AnalyzeAction buildConfiguration="Debug"/>
    <ArchiveAction buildConfiguration="Release" revealArchiveInOrganizer="YES"/>
  </Scheme>
XML
File.write(File.join(scheme_dir, 'VertaGlasses.xcscheme'), scheme)
puts "scheme written"
